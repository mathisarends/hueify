import asyncio
import gc
import weakref
from collections.abc import AsyncIterator, Callable, Coroutine
from contextlib import aclosing, suppress
from uuid import UUID

import httpx2
import pytest
import pytest_asyncio

from hueify import (
    HueEvent,
    LightEvent,
    ReconnectPolicy,
    RetryEvent,
    StreamAuthenticationError,
    Watch,
)
from hueify.clip import EventStream
from hueify.credentials import HueBridgeCredentials

from .streams import EventSource

QUICK = ReconnectPolicy(initial_backoff=0.001, max_backoff=0.001)


def make_events(
    transport: httpx2.AsyncBaseTransport, policy: ReconnectPolicy = QUICK
) -> EventStream:
    credentials = HueBridgeCredentials(HUE_BRIDGE_IP="192.0.2.1", HUE_APP_KEY="a" * 40)
    return EventStream(credentials, policy, transport=transport)


async def subscribed(events: EventStream) -> None:
    """The first subscription starts the stream in the same step."""
    while not events.running:
        await asyncio.sleep(0)


def handshake_retry(attempt: int) -> RetryEvent:
    return RetryEvent(
        source="entertainment",
        attempt=attempt,
        max_retries=3,
        delay_seconds=0.0,
        phase="cookie",
    )


async def hang(request: httpx2.Request) -> httpx2.Response:
    await asyncio.Event().wait()
    raise AssertionError("The bridge never answers")


def offline(request: httpx2.Request) -> httpx2.Response:
    raise httpx2.ConnectError("offline")


@pytest.fixture
def sse() -> EventSource:
    return EventSource()


@pytest_asyncio.fixture
async def events(sse: EventSource) -> AsyncIterator[EventStream]:
    """A stream that must not leave a task behind."""
    stream = make_events(httpx2.MockTransport(sse.respond))
    yield stream
    async with asyncio.timeout(1):
        await stream.close()
    assert asyncio.all_tasks() == {asyncio.current_task()}


class TestEntering:
    @pytest.mark.asyncio
    async def test_creating_a_watch_does_nothing(
        self, events: EventStream, sse: EventSource
    ) -> None:
        events.watch("light", LightEvent)
        await asyncio.sleep(0)

        assert not events.running
        assert sse.requests == []

    @pytest.mark.asyncio
    async def test_the_block_starts_once_the_connection_is_open(
        self, sse: EventSource
    ) -> None:
        accept = asyncio.Event()

        async def respond(request: httpx2.Request) -> httpx2.Response:
            await accept.wait()
            return sse.respond(request)

        events = make_events(httpx2.MockTransport(respond))
        async with asyncio.timeout(2):
            lights = events.watch("light", LightEvent)
            entering = asyncio.create_task(lights.__aenter__())
            await subscribed(events)
            assert not entering.done()

            accept.set()
            assert await entering is lights
            assert events.connected
            await events.close()

    @pytest.mark.asyncio
    async def test_a_timeout_while_entering_leaves_the_shared_stream_alone(
        self,
    ) -> None:
        events = make_events(httpx2.MockTransport(offline))
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.02), events.watch("light", LightEvent):
                pytest.fail("The bridge never accepted a connection")

        assert events.running
        async with asyncio.timeout(1):
            await events.close()

    @pytest.mark.asyncio
    async def test_a_rejected_key_is_raised_while_entering(
        self, events: EventStream, sse: EventSource
    ) -> None:
        sse.status = 403
        async with asyncio.timeout(2):
            with pytest.raises(StreamAuthenticationError) as caught:
                async with events.watch("light", LightEvent):
                    pytest.fail("The bridge rejected the key")

        assert caught.value is events.last_error

    @pytest.mark.asyncio
    @pytest.mark.parametrize("end", ["stop", "close"])
    async def test_a_stop_while_entering_does_not_report_a_ready_watch(
        self, end: str
    ) -> None:
        events = make_events(httpx2.MockTransport(hang))
        async with asyncio.timeout(2):
            lights = events.watch("light", LightEvent)
            entering = asyncio.create_task(lights.__aenter__())
            await subscribed(events)
            await getattr(events, end)()
            with pytest.raises(ConnectionError, match="before the event stream"):
                await entering

    @pytest.mark.asyncio
    async def test_closing_the_watch_interrupts_entering_it(self) -> None:
        events = make_events(httpx2.MockTransport(hang))
        async with asyncio.timeout(2):
            lights = events.watch("light", LightEvent)
            entering = asyncio.create_task(lights.__aenter__())
            await subscribed(events)
            await lights.aclose()
            with pytest.raises(ConnectionError):
                await entering
            await events.close()

    @pytest.mark.asyncio
    async def test_a_watch_that_has_ended_cannot_be_entered_again(
        self, events: EventStream
    ) -> None:
        lights = events.watch("light", LightEvent)
        async with asyncio.timeout(2):
            async with lights:
                assert events.connected
            with pytest.raises(RuntimeError, match="has ended"):
                await lights.__aenter__()


class TestLookup:
    @pytest.mark.asyncio
    async def test_entering_and_iterating_look_the_ids_up_once_before_connecting(
        self, events: EventStream, sse: EventSource
    ) -> None:
        running: list[bool] = []

        async def lookup() -> set[UUID]:
            running.append(events.running)
            return {UUID(int=2)}

        async with (
            asyncio.timeout(2),
            events.watch("light", LightEvent, resource_id=lookup) as lights,
        ):
            sse.send(1)
            sse.send(2)
            assert (await anext(lights)).id == UUID(int=2)
        assert running == [False]

    @pytest.mark.asyncio
    async def test_a_failed_lookup_ends_the_watch_without_connecting(
        self, events: EventStream, sse: EventSource
    ) -> None:
        async def lookup() -> set[UUID]:
            raise LookupError("no such room")

        lights = events.watch("light", LightEvent, resource_id=lookup)
        with pytest.raises(LookupError, match="no such room"):
            await anext(lights)

        assert await anext(lights, None) is None
        assert sse.requests == []

    @pytest.mark.asyncio
    async def test_closing_during_the_lookup_ends_the_read(
        self, events: EventStream
    ) -> None:
        looking, found = asyncio.Event(), asyncio.Event()

        async def lookup() -> set[UUID]:
            looking.set()
            await found.wait()
            return {UUID(int=1)}

        async with asyncio.timeout(2):
            lights = events.watch("light", LightEvent, resource_id=lookup)
            reading = asyncio.create_task(anext(lights, None))
            await looking.wait()
            await lights.aclose()
            found.set()
            assert await reading is None


class TestLeaving:
    @pytest.mark.asyncio
    async def test_leaving_early_discards_the_rest_and_spares_other_watches(
        self, events: EventStream, sse: EventSource
    ) -> None:
        async with asyncio.timeout(2), events.watch("*", HueEvent) as everything:
            async with events.watch("light", LightEvent) as lights:
                for number in (1, 2):
                    sse.send(number)
                    await anext(everything)
                async for light in lights:
                    assert light.id == UUID(int=1)
                    break
            assert await anext(lights, None) is None
            sse.send(3)
            assert (await anext(everything)).id == UUID(int=3)

    @pytest.mark.asyncio
    async def test_a_read_that_timed_out_can_be_repeated_inside_the_block(
        self, events: EventStream, sse: EventSource
    ) -> None:
        async with asyncio.timeout(2), events.watch("light", LightEvent) as lights:
            with pytest.raises(TimeoutError):
                await asyncio.wait_for(anext(lights), timeout=0.01)
            sse.send(1)
            assert (await anext(lights)).id == UUID(int=1)

    @pytest.mark.asyncio
    async def test_closing_twice_is_harmless_and_ends_a_waiting_reader(
        self, events: EventStream
    ) -> None:
        async with asyncio.timeout(2), aclosing(events.watch("*", HueEvent)) as watch:
            reading = asyncio.create_task(anext(watch, None))
            await subscribed(events)
            await watch.aclose()
            await watch.aclose()
            assert await reading is None

    @pytest.mark.asyncio
    async def test_a_watch_refuses_a_second_consumer_and_keeps_the_first(
        self, events: EventStream, sse: EventSource
    ) -> None:
        async with asyncio.timeout(2), events.watch("light", LightEvent) as lights:
            first = asyncio.create_task(anext(lights))
            await asyncio.sleep(0)
            with pytest.raises(RuntimeError, match="Another task"):
                await anext(lights)
            sse.send(1)
            assert (await first).id == UUID(int=1)


async def leave_early(events: EventStream, lights: Watch[LightEvent]) -> None:
    async with lights:
        assert events.connected


async def fail_inside(events: EventStream, lights: Watch[LightEvent]) -> None:
    with suppress(ValueError):
        async with lights:
            raise ValueError("application")


async def time_out_entering(events: EventStream, lights: Watch[LightEvent]) -> None:
    with suppress(TimeoutError):
        async with asyncio.timeout(0):
            await lights.__aenter__()


async def cancel_the_reader(events: EventStream, lights: Watch[LightEvent]) -> None:
    reading = asyncio.create_task(anext(lights))
    await subscribed(events)
    reading.cancel()
    with suppress(asyncio.CancelledError):
        await reading


async def is_forgotten_after_reading(events: EventStream, sse: EventSource) -> bool:
    """Any other subscription would keep the change until somebody reads it."""
    async with events.watch("light", LightEvent) as lights:
        sse.send(1)
        change = weakref.ref(await anext(lights))
    gc.collect()
    return change() is None


class TestReleasing:
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "use", [leave_early, fail_inside, time_out_entering, cancel_the_reader]
    )
    async def test_a_finished_watch_stops_buffering_while_it_is_still_referenced(
        self,
        events: EventStream,
        sse: EventSource,
        use: Callable[[EventStream, Watch[LightEvent]], Coroutine[None, None, None]],
    ) -> None:
        async with asyncio.timeout(2):
            lights = events.watch("light", LightEvent)
            await use(events, lights)
            assert events.running
            assert await is_forgotten_after_reading(events, sse)
            assert await anext(lights, None) is None

    @pytest.mark.asyncio
    async def test_a_bare_break_releases_the_subscription_with_the_iterator(
        self, events: EventStream, sse: EventSource
    ) -> None:
        sse.send(1)
        async with asyncio.timeout(2):
            async for light in events.watch("light", LightEvent):
                assert light.id == UUID(int=1)
                break
            assert await is_forgotten_after_reading(events, sse)

    @pytest.mark.asyncio
    async def test_the_stream_drops_every_reference_to_a_finished_watch(
        self, events: EventStream
    ) -> None:
        ids = {UUID(int=1)}
        held = weakref.ref(ids)
        async with asyncio.timeout(2), events.watch("light", LightEvent, ids):
            assert events.connected

        del ids
        gc.collect()
        assert held() is None


class TestFailures:
    @pytest.mark.asyncio
    async def test_a_reconnect_keeps_the_subscription(
        self, events: EventStream, sse: EventSource
    ) -> None:
        async with asyncio.timeout(2), events.watch("light", LightEvent) as lights:
            for number in (1, 2, 3):
                sse.send(number)
                assert (await anext(lights)).id == UUID(int=number)
                sse.disconnect()
            sse.send(4)
            assert (await anext(lights)).id == UUID(int=4)
        assert len(sse.requests) == 4

    @pytest.mark.asyncio
    async def test_unread_changes_come_before_the_terminal_error(
        self, events: EventStream, sse: EventSource
    ) -> None:
        async with asyncio.timeout(2), events.watch("light", LightEvent) as lights:
            sse.send(1)
            sse.send(2)
            sse.status = 403
            sse.disconnect()
            while events.running:
                await asyncio.sleep(0)
            seen = [(await anext(lights)).id.int, (await anext(lights)).id.int]
            with pytest.raises(StreamAuthenticationError) as caught:
                await anext(lights)
            assert await anext(lights, None) is None
        assert seen == [1, 2]
        assert caught.value is events.last_error

    @pytest.mark.asyncio
    async def test_a_stream_that_ends_at_once_still_delivers_what_it_sent(self) -> None:
        def respond(request: httpx2.Request) -> httpx2.Response:
            change = LightEvent(id=UUID(int=1)).model_dump_json()
            return httpx2.Response(
                200,
                headers={"Content-Type": "text/event-stream"},
                content=f'data: [{{"data": [{change}]}}]\n\n',
            )

        events = make_events(
            httpx2.MockTransport(respond), ReconnectPolicy(max_retries=0)
        )
        async with asyncio.timeout(2), events.watch("light", LightEvent) as lights:
            assert (await anext(lights)).id == UUID(int=1)
            with pytest.raises(ConnectionError, match="exhausted"):
                await anext(lights)
        assert not events.running

    @pytest.mark.asyncio
    async def test_pending_events_add_up_what_the_watches_have_not_read(
        self, events: EventStream, sse: EventSource
    ) -> None:
        async with (
            asyncio.timeout(2),
            events.watch("light", LightEvent) as lights,
            events.watch("*", HueEvent) as everything,
        ):
            sse.send(1, "light")
            sse.send(2, "scene")
            while events.pending_events < 3:
                await asyncio.sleep(0)
            await anext(lights)
            await anext(everything)
            assert events.pending_events == 1
        assert events.pending_events == 0

    @pytest.mark.asyncio
    async def test_an_old_watch_does_not_report_the_failure_of_a_later_run(
        self, events: EventStream, sse: EventSource
    ) -> None:
        async with asyncio.timeout(2), events.watch("light", LightEvent) as lights:
            await events.stop()
            sse.status = 403
            with pytest.raises(StreamAuthenticationError):
                await events.start(timeout_seconds=1)
            assert await anext(lights, None) is None


class TestConnectionDiagnostics:
    @pytest.mark.asyncio
    async def test_one_watch_sees_startup_reconnect_stop_and_restart(
        self, events: EventStream, sse: EventSource
    ) -> None:
        async with asyncio.timeout(2), events.watch_connection() as changes:
            assert not events.running
            seen = [(await anext(changes)).connected]
            await events.start(timeout_seconds=1)
            seen.append((await anext(changes)).connected)
            sse.disconnect()
            seen += [(await anext(changes)).connected for _ in range(2)]
            await events.stop()
            seen.append((await anext(changes)).connected)
            await events.start(timeout_seconds=1)
            seen.append((await anext(changes)).connected)
            assert seen == [False, True, False, True, False, True]
            assert len(sse.requests) == 3

    @pytest.mark.asyncio
    async def test_the_first_status_is_the_one_at_subscription(
        self, events: EventStream
    ) -> None:
        async with asyncio.timeout(2):
            await events.start(timeout_seconds=1)
            async with events.watch_connection() as changes:
                assert await anext(changes) == events.status
                await events.close()
                assert (await anext(changes)).connected is False
                assert await anext(changes, None) is None

    @pytest.mark.asyncio
    async def test_a_consumer_that_falls_behind_still_gets_the_latest_status(
        self, events: EventStream, sse: EventSource
    ) -> None:
        async with asyncio.timeout(2), events.watch_connection() as changes:
            await events.start(timeout_seconds=1)
            for connection in range(1, 30):
                assert len(sse.requests) == connection
                sse.disconnect()
                while len(sse.requests) == connection or not events.connected:
                    await asyncio.sleep(0)
            latest = events.status
            seen = [await anext(changes) for _ in range(16)]
        assert seen[-1] == latest
        assert [status.connected for status in seen] == [False, True] * 8


class TestRetryDiagnostics:
    @pytest.mark.asyncio
    async def test_retries_of_the_event_stream_arrive_in_order(self) -> None:
        policy = ReconnectPolicy(
            initial_backoff=0.001, max_backoff=0.001, max_retries=3
        )
        events = make_events(httpx2.MockTransport(offline), policy)
        async with asyncio.timeout(2), events.watch_retries() as retries:
            with pytest.raises(httpx2.ConnectError):
                await events.start(timeout_seconds=1)
            seen = [await anext(retries) for _ in range(3)]
            # The stream has given up, but a later run could still report.
            later = asyncio.create_task(anext(retries, None))
            await asyncio.sleep(0)
            assert not later.done()
            await events.close()
            assert await later is None
        assert [(retry.source, retry.attempt) for retry in seen] == [
            ("sse", 1),
            ("sse", 2),
            ("sse", 3),
        ]

    @pytest.mark.asyncio
    async def test_a_consumer_that_falls_behind_keeps_the_latest_retries(
        self, events: EventStream
    ) -> None:
        async with (
            asyncio.timeout(2),
            events.watch_retries() as slow,
            events.watch_retries() as fast,
        ):
            for attempt in range(1, 41):
                events.report_retry(handshake_retry(attempt))
                assert (await anext(fast)).attempt == attempt
            seen = [(await anext(slow)).attempt for _ in range(16)]
        assert seen == list(range(25, 41))
        assert not events.running

    @pytest.mark.asyncio
    async def test_unread_retries_outlast_the_client(self, events: EventStream) -> None:
        async with asyncio.timeout(2), events.watch_retries() as retries:
            events.report_retry(handshake_retry(1))
            await events.close()
            assert await anext(retries) == handshake_retry(1)
            assert await anext(retries, None) is None

    @pytest.mark.asyncio
    async def test_a_closed_client_refuses_new_diagnostics(
        self, events: EventStream
    ) -> None:
        await events.close()
        with pytest.raises(RuntimeError, match="closed"):
            await anext(events.watch_retries())
        with pytest.raises(RuntimeError, match="closed"):
            await anext(events.watch_connection())
