import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import aclosing
from dataclasses import dataclass, field
from functools import partial
from typing import assert_type
from uuid import UUID

import httpx2
import pytest

from hueify import (
    EventOverflowError,
    GroupEvent,
    Hue,
    HueEvent,
    LightEvent,
    RoomEvent,
    StreamAuthenticationError,
    ZoneEvent,
)


@dataclass(slots=True)
class EventSource:
    chunks: asyncio.Queue[bytes] = field(default_factory=asyncio.Queue)
    requests: list[httpx2.Request] = field(default_factory=list)
    status: int = 200

    def send(self, number: int, kind: str = "light") -> None:
        change = {"id": str(UUID(int=number)), "type": kind}
        msg = json.dumps([{"type": "update", "data": [change]}])
        self.chunks.put_nowait(f"data: {msg}\n\n".encode())

    def respond(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        return httpx2.Response(
            self.status,
            headers={"Content-Type": "text/event-stream"},
            content=self.body(),
        )

    async def body(self) -> AsyncIterator[bytes]:
        while True:
            yield await self.chunks.get()


@pytest.fixture
def sse(monkeypatch, hue) -> EventSource:
    # Construct the REST client first. Only the SSE client uses this transport.
    source = EventSource()
    factory = partial(
        httpx2.AsyncClient, transport=httpx2.MockTransport(source.respond)
    )
    monkeypatch.setattr(httpx2, "AsyncClient", factory)
    return source


@pytest.mark.asyncio
async def test_shared_stream_filters_and_releases_iterators(
    hue: Hue, sse: EventSource
) -> None:
    desk = hue.lights.by_id(UUID(int=3))
    async with (
        asyncio.timeout(2),
        aclosing(hue.watch()) as all_events,
        aclosing(hue.lights.watch()) as lights,
        aclosing(desk.watch()) as changes,
    ):
        assert not hue.events.running
        sse.send(1, "future")
        sse.send(2)
        sse.send(3)
        first, light, change = await asyncio.gather(
            anext(all_events), anext(lights), anext(changes)
        )
        assert first.type == "future"
        assert isinstance(light, LightEvent)
        assert light.id == UUID(int=2)
        assert change.id == desk.id
        assert change.operation == "update"
        assert len(sse.requests) == 1
        await lights.aclose()
        sse.send(4)
        sse.send(3)
        again = assert_type(await anext(changes), LightEvent)
        assert again.id == desk.id
    assert hue.events.running
    await hue.close()
    assert not hue.events.running


@pytest.mark.asyncio
async def test_groups_follow_only_room_and_zone_changes(
    hue: Hue, sse: EventSource
) -> None:
    seen: list[GroupEvent] = []

    @hue.groups.on_change
    async def receive(event: GroupEvent) -> None:
        seen.append(event)

    async with asyncio.timeout(2), aclosing(hue.groups.watch()) as changes:
        sse.send(1, "light")
        sse.send(2, "room")
        sse.send(3, "grouped_light")
        sse.send(4, "zone")
        room = assert_type(await anext(changes), GroupEvent)
        zone = await anext(changes)
        assert isinstance(room, RoomEvent)
        assert isinstance(zone, ZoneEvent)
        assert seen == [room, zone]
        hue.groups.off_change(receive)
        sse.send(5, "room")
        assert (await anext(changes)).id == UUID(int=5)
        assert seen == [room, zone]
        assert len(sse.requests) == 1


@pytest.mark.asyncio
async def test_removing_group_handler_keeps_its_all_events_subscription(
    hue: Hue, sse: EventSource
) -> None:
    seen: list[HueEvent] = []

    async def receive(event: HueEvent) -> None:
        seen.append(event)

    hue.events.on("*", receive)
    hue.groups.on_change(receive)
    hue.groups.off_change(receive)
    async with asyncio.timeout(2), aclosing(hue.watch()) as changes:
        sse.send(1, "light")
        sse.send(2, "zone")
        light = await anext(changes)
        zone = await anext(changes)
        assert seen == [light, zone]


@pytest.mark.asyncio
async def test_decorator_is_lazy_until_registered_and_can_be_removed(
    hue: Hue, sse: EventSource
) -> None:
    desk = hue.lights.by_id(UUID(int=1))
    seen: list[UUID] = []
    assert not hue.events.running

    @desk.on_change
    async def receive(event: LightEvent) -> None:
        seen.append(event.id)

    async with asyncio.timeout(2), aclosing(hue.lights.watch()) as changes:
        assert hue.events.running
        sse.send(2)
        sse.send(1)
        sse.send(3)
        assert (await anext(changes)).id == UUID(int=2)
        assert (await anext(changes)).id == desk.id
        assert (await anext(changes)).id == UUID(int=3)
        assert seen == [desk.id]
        hue.lights.by_id(desk.id).off_change(receive)
        sse.send(1)
        sse.send(4)
        await anext(changes)
        assert (await anext(changes)).id == UUID(int=4)
        assert seen == [desk.id]


@pytest.mark.asyncio
async def test_closed_client_cannot_reopen_from_an_old_handle(
    hue: Hue, sse: EventSource
) -> None:
    desk = hue.lights.by_id(UUID(int=3))
    await hue.close()
    async with asyncio.timeout(2):
        with pytest.raises(RuntimeError, match="closed"):
            await anext(desk.watch())
    assert not hue.events.running
    assert sse.requests == []


@pytest.mark.asyncio
async def test_terminal_failure_is_raised_by_iterator(
    hue: Hue, sse: EventSource
) -> None:
    sse.status = 403
    async with asyncio.timeout(2):
        with pytest.raises(StreamAuthenticationError):
            await anext(hue.watch())
    assert len(sse.requests) == 1


@pytest.mark.asyncio
async def test_close_releases_pending_iterator(hue: Hue, sse: EventSource) -> None:
    async with asyncio.timeout(2), aclosing(hue.watch()) as changes:
        sse.send(1)
        await anext(changes)
        await hue.close()
        assert await anext(changes, None) is None


@pytest.mark.asyncio
async def test_slow_consumer_is_told_to_resync_without_blocking_others(
    monkeypatch,
) -> None:
    source = EventSource()
    async with (
        asyncio.timeout(2),
        Hue("192.0.2.1", "a" * 40, event_queue_size=1) as client,
    ):
        factory = partial(
            httpx2.AsyncClient, transport=httpx2.MockTransport(source.respond)
        )
        monkeypatch.setattr(httpx2, "AsyncClient", factory)
        async with (
            aclosing(client.lights.watch()) as slow,
            aclosing(client.watch()) as fast,
        ):
            source.send(1)
            await asyncio.gather(anext(slow), anext(fast))
            source.send(2)
            assert (await anext(fast)).id == UUID(int=2)
            source.send(3)
            assert (await anext(fast)).id == UUID(int=3)
            assert (await anext(slow)).id == UUID(int=2)
            with pytest.raises(EventOverflowError):
                await anext(slow)
            source.send(4)
            assert (await anext(fast)).id == UUID(int=4)
