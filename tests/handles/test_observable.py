import asyncio
from collections.abc import AsyncIterator
from contextlib import aclosing
from typing import assert_type
from uuid import UUID

import httpx2
import pytest
import pytest_asyncio

from hueify import (
    ConnectionStatus,
    EventOverflowError,
    GroupEvent,
    Hue,
    HueEvent,
    LightEvent,
    ReconnectPolicy,
    RoomEvent,
    StreamAuthenticationError,
    Watch,
    ZoneEvent,
)

from ..clip.events.streams import EventSource

# The callbacks stay tested until they are removed.
pytestmark = pytest.mark.filterwarnings("ignore:.*Callbacks will be removed")


async def catch_up(seen: list, count: int) -> None:
    """Callbacks run on their own schedule, independently of iterators."""
    while len(seen) < count:
        await asyncio.sleep(0)


@pytest.fixture
def sse() -> EventSource:
    return EventSource()


@pytest_asyncio.fixture
async def hue(sse: EventSource) -> AsyncIterator[Hue]:
    transport = httpx2.MockTransport(sse.respond)
    policy = ReconnectPolicy(initial_backoff=0.001, max_backoff=0.001)
    async with Hue(
        "192.0.2.1", "a" * 40, reconnect=policy, transport=transport
    ) as client:
        yield client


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
@pytest.mark.parametrize("connected", [False, True])
async def test_an_entered_watch_sees_a_change_that_arrives_during_the_write(
    sse: EventSource, connected: bool
) -> None:
    writes: list[str] = []

    async def respond(request: httpx2.Request) -> httpx2.Response:
        if request.method == "GET":
            return sse.respond(request)
        writes.append(request.url.path)
        sse.send(1)
        while hue.events.last_event_at is None:
            await asyncio.sleep(0)
        return httpx2.Response(200, json={"data": [], "errors": []})

    transport = httpx2.MockTransport(respond)
    async with (
        asyncio.timeout(2),
        Hue("192.0.2.1", "a" * 40, transport=transport) as hue,
    ):
        desk = hue.lights.by_id(UUID(int=1))
        if connected:
            await hue.events.start(timeout_seconds=1)
        assert hue.events.connected is connected

        async with desk.watch() as changes:
            assert_type(changes, Watch[LightEvent])
            assert hue.events.connected
            await desk.on()
            assert writes == [f"/clip/v2/resource/light/{desk.id}"]
            change = assert_type(await anext(changes), LightEvent)
            assert change.operation == "update"

            # The next change is a new one, so the first did not arrive twice.
            repeated = asyncio.create_task(anext(changes))
            await asyncio.sleep(0)
            assert not repeated.done()
            sse.send(1)
            assert (await repeated).id == desk.id
        assert len(sse.requests) == 1


@pytest.mark.asyncio
async def test_a_failing_consumer_reaches_its_owner_and_spares_the_client(
    hue: Hue, sse: EventSource
) -> None:
    handled: list[UUID] = []

    async def watch_lights() -> None:
        async for change in hue.lights.watch():
            handled.append(change.id)

    async def watch_buttons() -> None:
        async for _ in hue.buttons.watch():
            while not handled:
                await asyncio.sleep(0)
            raise ValueError("The show failed")

    async with asyncio.timeout(2):
        with pytest.raises(ExceptionGroup) as caught:
            async with asyncio.TaskGroup() as tasks:
                tasks.create_task(watch_buttons())
                tasks.create_task(watch_lights())
                sse.send(1, "button")
                sse.send(2, "light")

        assert caught.group_contains(ValueError, match="The show failed")
        assert handled == [UUID(int=2)]
        async with hue.lights.watch() as lights:
            sse.send(3)
            assert (await anext(lights)).id == UUID(int=3)
    assert len(sse.requests) == 1


@pytest.mark.asyncio
async def test_callbacks_warn_at_the_line_that_uses_them(hue: Hue) -> None:
    async def receive(_: object) -> None:
        """Never called: the bridge stays silent."""

    uses = [
        lambda: hue.lights.on_change(receive),
        lambda: hue.lights.off_change(receive),
        lambda: hue.events.on("light", receive),
        lambda: hue.events.off("light", receive),
        lambda: hue.events.on_connection_change(receive),
        lambda: hue.events.off_connection_change(receive),
        lambda: hue.events.on_retry(receive),
        lambda: hue.events.off_retry(receive),
    ]
    with pytest.warns(DeprecationWarning, match="will be removed") as warned:
        for use in uses:
            use()
    assert [warning.filename for warning in warned] == [__file__] * len(uses)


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
        await catch_up(seen, 2)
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
        await catch_up(seen, 2)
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
        await catch_up(seen, 1)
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
@pytest.mark.parametrize("buffered", [0, 2])
@pytest.mark.parametrize("end", ["stop", "close"])
async def test_stopping_ends_iterators_and_discards_their_buffer(
    hue: Hue, sse: EventSource, end: str, buffered: int
) -> None:
    async with (
        asyncio.timeout(2),
        aclosing(hue.lights.watch()) as lights,
        aclosing(hue.watch()) as all_events,
    ):
        sse.send(1)
        await asyncio.gather(anext(lights), anext(all_events))
        for _ in range(buffered):
            sse.send(2)
            await anext(all_events)
        pending = asyncio.create_task(anext(all_events, None))
        await asyncio.sleep(0)

        await (hue.close() if end == "close" else hue.events.stop())

        assert await pending is None
        assert await anext(lights, None) is None


@pytest.mark.asyncio
async def test_an_iterator_after_a_restart_gets_only_new_changes(
    hue: Hue, sse: EventSource
) -> None:
    async with (
        asyncio.timeout(2),
        aclosing(hue.lights.watch()) as before,
        aclosing(hue.lights.watch()) as after,
    ):
        sse.send(1)
        await anext(before)
        await hue.events.stop()
        restarted = asyncio.create_task(anext(after))
        await asyncio.sleep(0)
        sse.send(2)
        assert (await restarted).id == UUID(int=2)
        assert len(sse.requests) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["room", "zone"])
async def test_a_group_buffers_only_the_changes_of_its_own_lights(
    sse: EventSource, wire, lamp, office, kind: str
) -> None:
    def respond(request: httpx2.Request) -> httpx2.Response:
        is_stream = request.url.path.startswith("/eventstream/")
        return sse.respond(request) if is_stream else wire.respond(request)

    children = [
        lamp["owner"] if kind == "room" else {"rid": lamp["id"], "rtype": "light"}
    ]
    wire.send({**office, "type": kind, "children": children})
    wire.send(lamp)
    transport = httpx2.MockTransport(respond)
    async with (
        asyncio.timeout(2),
        Hue("192.0.2.1", "a" * 40, event_queue_size=1, transport=transport) as hue,
    ):
        groups = hue.rooms if kind == "room" else hue.zones
        group = groups.by_id(office["id"])
        async with (
            aclosing(group.lights.watch()) as members,
            aclosing(hue.watch()) as all_events,
        ):
            sse.send(1)
            first, _ = await asyncio.gather(anext(members), anext(all_events))
            assert first.id == UUID(int=1)
            for number in (10, 11, 1):
                sse.send(number)
                await anext(all_events)
            assert (await anext(members)).id == UUID(int=1)

            for _ in range(2):
                sse.send(1)
                await anext(all_events)
            assert (await anext(members)).id == UUID(int=1)
            with pytest.raises(EventOverflowError):
                await anext(members)


@pytest.mark.asyncio
async def test_slow_consumer_is_told_to_resync_without_blocking_others(
    sse: EventSource,
) -> None:
    transport = httpx2.MockTransport(sse.respond)
    async with (
        asyncio.timeout(2),
        Hue("192.0.2.1", "a" * 40, event_queue_size=1, transport=transport) as client,
        aclosing(client.lights.watch()) as slow,
        aclosing(client.watch()) as fast,
    ):
        sse.send(1)
        await asyncio.gather(anext(slow), anext(fast))
        sse.send(2)
        assert (await anext(fast)).id == UUID(int=2)
        sse.send(3)
        assert (await anext(fast)).id == UUID(int=3)
        assert (await anext(slow)).id == UUID(int=2)
        with pytest.raises(EventOverflowError):
            await anext(slow)
        sse.send(4)
        assert (await anext(fast)).id == UUID(int=4)


@pytest.mark.asyncio
async def test_a_busy_callback_delays_neither_iterators_nor_reconnects() -> None:
    """The callback stands for a light show that the next button press ends."""
    sse = EventSource()
    entered, show_over = asyncio.Event(), asyncio.Event()
    policy = ReconnectPolicy(initial_backoff=0.001, max_backoff=0.001)
    online: list[bool] = []
    async with (
        asyncio.timeout(3),
        Hue(
            "192.0.2.1",
            "a" * 40,
            reconnect=policy,
            event_queue_size=2,
            transport=httpx2.MockTransport(sse.respond),
        ) as hue,
        aclosing(hue.buttons.watch()) as buttons,
    ):

        @hue.lights.on_change
        async def run_show(event: LightEvent) -> None:
            entered.set()
            await show_over.wait()

        @hue.events.on_connection_change
        async def observe(status: ConnectionStatus) -> None:
            online.append(status.connected)

        sse.send(1, "light")
        await entered.wait()
        # More events than the callback queue holds, across several connections.
        for number in range(2, 8):
            change = asyncio.create_task(anext(buttons))
            await asyncio.sleep(0)
            sse.send(number, "button")
            assert (await change).id == UUID(int=number)
            sse.disconnect()
            while len(sse.requests) < number:
                await asyncio.sleep(0)

        assert online == [True, False]
        show_over.set()
        await catch_up(online, 3)
        assert online == [True, False, True]


@pytest.mark.asyncio
async def test_a_terminal_failure_reaches_iterators_past_a_busy_callback(
    hue: Hue, sse: EventSource
) -> None:
    entered = asyncio.Event()

    @hue.lights.on_change
    async def block(event: LightEvent) -> None:
        entered.set()
        await asyncio.Event().wait()

    async with asyncio.timeout(3), aclosing(hue.buttons.watch()) as buttons:
        sse.send(1, "light")
        sse.send(2, "button")
        assert (await anext(buttons)).id == UUID(int=2)
        await entered.wait()
        sse.status = 403
        sse.disconnect()
        with pytest.raises(StreamAuthenticationError):
            await anext(buttons)


@pytest.mark.asyncio
async def test_a_background_start_leaves_a_rejected_key_to_iterators(
    hue: Hue, sse: EventSource
) -> None:
    sse.status = 403
    online: list[bool] = []

    @hue.events.on_connection_change
    async def observe(status: ConnectionStatus) -> None:
        online.append(status.connected)

    async with asyncio.timeout(2):
        await hue.events.start()
        while hue.events.running:
            await asyncio.sleep(0)
        assert online == []
        assert isinstance(hue.events.last_error, StreamAuthenticationError)
        with pytest.raises(StreamAuthenticationError):
            await anext(hue.lights.watch())
        assert len(sse.requests) == 2
