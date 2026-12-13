import asyncio
import json
import time
from collections.abc import AsyncIterator
from contextlib import aclosing
from dataclasses import dataclass, field
from unittest.mock import AsyncMock, patch
from uuid import UUID

import httpx2
import pytest

from hueify import StreamAuthenticationError, Watch
from hueify.clip.events import (
    EventStream,
    ReconnectPolicy,
    RetryEvent,
    stream,
)
from hueify.clip.models import LightEvent, ResourceType
from hueify.credentials import HueBridgeCredentials

from .streams import managed_stream

# Keeps the supervisor's backoff below a millisecond so tests stay fast.
INSTANT_RETRY = ReconnectPolicy(initial_backoff=0.001, max_backoff=0.001)


class _FakeClock:
    """Replays fixed `time.monotonic()` readings so "healthy" uptime can be
    simulated without the test actually waiting for it."""

    def __init__(self, readings: list[float]) -> None:
        self._readings = readings
        self._index = 0

    def __call__(self) -> float:
        reading = self._readings[min(self._index, len(self._readings) - 1)]
        self._index += 1
        return reading


class _FakeModule:
    """Delegates to a real module except for the overridden attributes.

    Patching `time.monotonic` or `asyncio.sleep` directly would corrupt
    asyncio's own event-loop clock, since the loop also reads them. Swapping
    the whole `time`/`asyncio` name inside `stream.py`'s namespace for one of
    these keeps the fake confined to the module under test.
    """

    def __init__(self, real_module: object, **overrides: object) -> None:
        self._real_module = real_module
        self._overrides = overrides

    def __getattr__(self, name: str) -> object:
        if name in self._overrides:
            return self._overrides[name]
        return getattr(self._real_module, name)


def make_events(
    policy: ReconnectPolicy | None = None,
    *,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> EventStream:
    credentials = HueBridgeCredentials(
        hue_bridge_ip="192.168.1.1",
        hue_app_key="a" * 20,
    )
    return EventStream(credentials, policy, transport=transport)


async def close_and_read(
    events: EventStream, retries: Watch[RetryEvent]
) -> list[RetryEvent]:
    """Everything that was reported until the stream closed."""
    await events.close()
    return [retry async for retry in retries]


def make_light_event() -> LightEvent:
    return LightEvent(
        id="00000000-0000-0000-0000-000000000001",
        type=ResourceType.LIGHT,
    )


async def never_returns() -> None:
    await asyncio.Event().wait()


@dataclass(slots=True)
class OneLightBridge:
    """Sends one light event on every connection and then keeps it open.

    A test can clear ``may_disconnect`` to hold up the end of a connection.
    """

    connections: int = 0
    disconnecting: asyncio.Event = field(default_factory=asyncio.Event)
    may_disconnect: asyncio.Event = field(default_factory=asyncio.Event)

    def __post_init__(self) -> None:
        self.may_disconnect.set()

    def events(self) -> EventStream:
        return make_events(transport=httpx2.MockTransport(self._respond))

    def _respond(self, request: httpx2.Request) -> httpx2.Response:
        self.connections += 1
        return httpx2.Response(
            200, headers={"Content-Type": "text/event-stream"}, content=self._body()
        )

    async def _body(self) -> AsyncIterator[bytes]:
        event = make_light_event().model_dump(mode="json")
        yield f"data: {json.dumps([{'data': [event]}])}\n\n".encode()
        try:
            await never_returns()
        finally:
            self.disconnecting.set()
            await self.may_disconnect.wait()


class TestConnectionAccessors:
    @pytest.mark.asyncio
    async def test_status_reflects_the_underlying_connection(self) -> None:
        events = make_events()

        events._connection.opened()

        assert events.status.connected is True
        await events.stop()

    @pytest.mark.asyncio
    async def test_last_event_at_reflects_the_underlying_connection(self) -> None:
        events = make_events()

        events._connection.record_event()

        assert events.last_event_at is not None
        await events.stop()


class TestLifecycle:
    @pytest.mark.asyncio
    async def test_starting_twice_is_a_harmless_no_op(self) -> None:
        events = make_events()

        with patch.object(
            events._stream, "run_once", new=AsyncMock(side_effect=never_returns)
        ) as run_once:
            await events.start()
            first_task = events._task

            await events.start()

            assert events._task is first_task
            run_once.assert_awaited_once()
            await events.stop()

    @pytest.mark.asyncio
    async def test_start_is_explicit_and_runs_in_background(self) -> None:
        events = make_events()

        with patch.object(
            events._stream, "run_once", new=AsyncMock(side_effect=never_returns)
        ):
            assert events.running is False

            await events.start()

            assert events.running is True
            await events.stop()

        assert events.running is False

    @pytest.mark.asyncio
    async def test_stop_leaves_the_stream_disconnected(self) -> None:
        events = make_events()

        async def stay_connected() -> None:
            events._connection.opened()
            await never_returns()

        with patch.object(
            events._stream, "run_once", new=AsyncMock(side_effect=stay_connected)
        ):
            await events.start()
            await events.wait_connected(timeout_seconds=1)

            await events.stop()

        assert events.connected is False
        assert events.running is False

    @pytest.mark.asyncio
    async def test_wait_connected_times_out_while_the_bridge_is_unreachable(
        self,
    ) -> None:
        events = make_events(INSTANT_RETRY)

        with patch.object(
            events._stream,
            "run_once",
            new=AsyncMock(side_effect=httpx2.ConnectError("refused")),
        ):
            await events.start()

            assert await events.wait_connected(timeout_seconds=0.05) is False
            await events.stop()


class TestStartWithTimeout:
    @pytest.mark.asyncio
    async def test_falsy_policy_still_stops_after_the_requested_limit(self) -> None:
        class NoRetries(ReconnectPolicy):
            def __bool__(self) -> bool:
                return False

        events = make_events(NoRetries(max_retries=0))
        async with managed_stream(events):
            with patch.object(
                events._stream, "run_once", side_effect=httpx2.ConnectError("offline")
            ) as connect:
                with pytest.raises(httpx2.ConnectError, match="offline"):
                    await events.start(timeout_seconds=1)
                assert not events.running
                connect.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_returns_once_the_connection_is_open(self) -> None:
        events = make_events()

        async def stay_connected() -> None:
            events._connection.opened()
            await never_returns()

        with patch.object(
            events._stream, "run_once", new=AsyncMock(side_effect=stay_connected)
        ):
            await events.start(timeout_seconds=1)

            assert events.connected is True
            await events.stop()

    @pytest.mark.asyncio
    async def test_raises_when_the_bridge_stays_unreachable(self) -> None:
        events = make_events(INSTANT_RETRY)

        with patch.object(
            events._stream, "run_once", new=AsyncMock(side_effect=never_returns)
        ):
            with pytest.raises(TimeoutError):
                await events.start(timeout_seconds=0.05)

            # Waiting in vain does not stop the stream from trying.
            assert events.running is True
            await events.stop()

    @pytest.mark.asyncio
    async def test_terminal_authentication_failure_interrupts_startup_wait(
        self,
    ) -> None:
        events = make_events(INSTANT_RETRY)
        error = StreamAuthenticationError("rejected")

        with (
            patch.object(events._stream, "run_once", new=AsyncMock(side_effect=error)),
            pytest.raises(StreamAuthenticationError) as caught,
        ):
            async with asyncio.timeout(1):
                await events.start(timeout_seconds=30)

        assert caught.value is error
        assert not events.running
        await events.stop()

    @pytest.mark.asyncio
    async def test_retryable_failure_allows_startup_to_wait_for_recovery(self) -> None:
        events = make_events(INSTANT_RETRY)
        error = httpx2.ConnectError("refused")
        attempts = 0

        async def connect() -> None:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise error
            events._connection.opened()
            await never_returns()

        with patch.object(events._stream, "run_once", side_effect=connect) as run_once:
            async with managed_stream(events):
                await events.start(timeout_seconds=1)
                assert events.connected
                assert run_once.await_count == 2

    @pytest.mark.asyncio
    async def test_startup_timeout_reports_retryable_error_and_allows_recovery(
        self,
    ) -> None:
        events = make_events(INSTANT_RETRY)
        error = httpx2.ConnectError("refused")
        allow_connection = asyncio.Event()
        first_attempt = True

        async def connect() -> None:
            nonlocal first_attempt
            if first_attempt:
                first_attempt = False
                raise error
            await allow_connection.wait()
            events._connection.opened()
            await never_returns()

        with patch.object(events._stream, "run_once", side_effect=connect):
            async with managed_stream(events):
                with pytest.raises(httpx2.ConnectError) as caught:
                    await events.start(timeout_seconds=0.05)

                assert caught.value is error
                assert events.running
                allow_connection.set()
                assert await events.wait_connected(timeout_seconds=1)


class TestReconnecting:
    @pytest.mark.asyncio
    async def test_retries_until_the_bridge_accepts_the_connection(self) -> None:
        events = make_events(INSTANT_RETRY)
        attempts = 0

        async def flaky() -> None:
            nonlocal attempts
            attempts += 1
            if attempts < 3:
                raise httpx2.ConnectError("refused")
            events._connection.opened()
            await never_returns()

        with patch.object(events._stream, "run_once", new=AsyncMock(side_effect=flaky)):
            await events.start()

            assert await events.wait_connected(timeout_seconds=1) is True
            assert attempts == 3
            await events.stop()

    @pytest.mark.asyncio
    async def test_reconnects_after_the_bridge_closes_the_stream(self) -> None:
        events = make_events(INSTANT_RETRY)
        reconnected = asyncio.Event()
        attempts = 0

        async def close_then_stay() -> None:
            nonlocal attempts
            attempts += 1
            if attempts > 1:
                reconnected.set()
                await never_returns()

        with patch.object(
            events._stream, "run_once", new=AsyncMock(side_effect=close_then_stay)
        ):
            await events.start()

            await asyncio.wait_for(reconnected.wait(), timeout=1)
            await events.stop()

    @pytest.mark.asyncio
    async def test_a_quiet_stream_is_reopened_at_once_without_a_retry(self) -> None:
        # A backoff this long would outlast the test, and no retry is allowed
        # at all - so the reconnect below can only be the immediate reopen.
        policy = ReconnectPolicy(initial_backoff=60, max_backoff=60, max_retries=0)
        events = make_events(policy)
        reopened = asyncio.Event()
        attempts = 0

        async def go_quiet_once() -> None:
            nonlocal attempts
            attempts += 1
            events._connection.opened()
            if attempts == 1:
                raise httpx2.ReadTimeout("no data")
            reopened.set()
            await never_returns()

        with patch.object(
            events._stream, "run_once", new=AsyncMock(side_effect=go_quiet_once)
        ):
            async with asyncio.timeout(1), events.watch_retries() as retries:
                await events.start()
                await reopened.wait()
                assert events.running
                assert events.last_error is None
                assert await close_and_read(events, retries) == []

    @pytest.mark.asyncio
    async def test_a_silent_bridge_is_probed_over_a_real_connection(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        connections = 0
        reopened = asyncio.Event()

        async def serve(
            reader: asyncio.StreamReader, writer: asyncio.StreamWriter
        ) -> None:
            nonlocal connections
            await reader.readuntil(b"\r\n\r\n")
            connections += 1
            if connections == 2:
                reopened.set()
            writer.write(
                b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\n\r\n: hi\n\n"
            )
            await writer.drain()
            # Say nothing more and hold the socket open until the client leaves.
            await reader.read()
            writer.close()

        monkeypatch.setenv("NO_PROXY", "127.0.0.1")
        server = await asyncio.start_server(serve, "127.0.0.1", 0)
        async with server:
            port = server.sockets[0].getsockname()[1]
            policy = ReconnectPolicy(
                read_timeout_seconds=0.2,
                initial_backoff=60,
                max_backoff=60,
                max_retries=0,
            )
            events = make_events(policy)
            monkeypatch.setattr(
                events._stream, "_url", f"http://127.0.0.1:{port}/eventstream/clip/v2"
            )
            async with asyncio.timeout(4), events.watch_retries() as retries:
                await events.start(timeout_seconds=2)
                await reopened.wait()

                assert events.running
                assert events.last_error is None
                assert await close_and_read(events, retries) == []

    @pytest.mark.asyncio
    async def test_a_bridge_that_never_answers_counts_as_a_failure(self) -> None:
        # The same timeout before the stream opened is no idle stream: the
        # bridge accepted the connection and then said nothing at all.
        events = make_events(INSTANT_RETRY)
        error = httpx2.ReadTimeout("no response")
        attempts = 0

        async def never_answer_once() -> None:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise error
            await never_returns()

        with patch.object(
            events._stream, "run_once", new=AsyncMock(side_effect=never_answer_once)
        ):
            async with asyncio.timeout(1), events.watch_retries() as retries:
                await events.start()
                while attempts < 2:
                    await asyncio.sleep(0)
                assert events.last_error is error
                retried = await close_and_read(events, retries)
        assert [event.attempt for event in retried] == [1]

    @pytest.mark.asyncio
    async def test_recovers_from_an_error_nobody_anticipated(self) -> None:
        events = make_events(INSTANT_RETRY)
        attempts = 0

        async def break_once() -> None:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise RuntimeError("bug")
            events._connection.opened()
            await never_returns()

        with patch.object(
            events._stream, "run_once", new=AsyncMock(side_effect=break_once)
        ):
            await events.start()

            assert await events.wait_connected(timeout_seconds=1) is True
            assert events.running
            await events.stop()

    @pytest.mark.asyncio
    async def test_retry_count_resets_on_recovery_and_auth_failure_emits_no_retry(self):
        attempts = 0

        def respond(request: httpx2.Request) -> httpx2.Response:
            nonlocal attempts
            attempts += 1
            if attempts <= 2:
                raise httpx2.ConnectError("disconnected", request=request)
            if attempts == 3:
                return httpx2.Response(
                    200,
                    headers={"Content-Type": "text/event-stream"},
                    content=b": hello\n\n",
                )
            return httpx2.Response(401)

        events = make_events(INSTANT_RETRY, transport=httpx2.MockTransport(respond))
        async with asyncio.timeout(1), events.watch_retries() as retries:
            await events.start()
            while events.running:
                await asyncio.sleep(0)
            assert isinstance(events.last_error, StreamAuthenticationError)
            retried = await close_and_read(events, retries)

        assert attempts == 4
        assert [event.attempt for event in retried] == [1, 2, 1]
        assert all(event.max_retries is None for event in retried)

    @pytest.mark.asyncio
    async def test_keeps_the_last_error_for_diagnostics(self) -> None:
        events = make_events(INSTANT_RETRY)
        failed = asyncio.Event()

        async def fail_then_stay() -> None:
            if not failed.is_set():
                failed.set()
                raise httpx2.ConnectError("refused")
            await never_returns()

        with patch.object(
            events._stream, "run_once", new=AsyncMock(side_effect=fail_then_stay)
        ):
            await events.start()
            await asyncio.wait_for(failed.wait(), timeout=1)
            await events.stop()

        assert isinstance(events.last_error, httpx2.ConnectError)

    @pytest.mark.asyncio
    async def test_clears_the_last_error_after_recovery(self) -> None:
        events = make_events(INSTANT_RETRY)
        attempts = 0

        async def fail_then_recover() -> None:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise httpx2.ConnectError("refused")
            events._connection.opened()
            await never_returns()

        with patch.object(
            events._stream, "run_once", new=AsyncMock(side_effect=fail_then_recover)
        ):
            await events.start()
            assert await events.wait_connected(timeout_seconds=1) is True
            assert events.last_error is None
            await events.stop()


class TestBackoffReset:
    @pytest.mark.asyncio
    async def test_resets_backoff_after_a_healthy_connection(self) -> None:
        # Two quick failures climb the backoff ladder, a third connection is
        # "healthy" long enough to reset it, and a fourth failure should see
        # the delay drop back down instead of continuing to climb.
        policy = ReconnectPolicy(
            initial_backoff=0.01,
            max_backoff=1.0,
            backoff_factor=10.0,
            healthy_after=0.05,
        )
        events = make_events(policy)
        attempts = 0
        delays: list[float] = []
        real_sleep = asyncio.sleep
        reached_fourth_attempt = asyncio.Event()

        async def flaky() -> None:
            nonlocal attempts
            attempts += 1
            if attempts < 3:
                raise httpx2.ConnectError("refused")
            if attempts == 3:
                raise httpx2.ReadError("reset")
            reached_fourth_attempt.set()
            await never_returns()

        async def recording_sleep(delay: float) -> None:
            # `start()` also yields via `asyncio.sleep(0)` - only the
            # supervisor's backoff delays are of interest here.
            if delay > 0:
                delays.append(delay)
            await real_sleep(0)

        clock = _FakeClock(
            [
                0,
                0.001,  # attempt 1: 0.001s elapsed - not healthy
                1,
                1.001,  # attempt 2: 0.001s elapsed - not healthy
                2,
                102,  # attempt 3: 100s elapsed - healthy, backoff resets
                100,  # attempt 4: started
            ]
        )

        fake_time = _FakeModule(time, monotonic=clock)
        fake_asyncio = _FakeModule(asyncio, sleep=recording_sleep)

        with (
            patch.object(events._stream, "run_once", new=AsyncMock(side_effect=flaky)),
            patch.object(stream, "time", new=fake_time),
            patch.object(stream, "asyncio", new=fake_asyncio),
        ):
            await events.start()
            await asyncio.wait_for(reached_fourth_attempt.wait(), timeout=1)
            await events.stop()

        # Attempt 2 climbed the ladder; attempt 3 (post-reset) drops back down
        # to the shortest delay instead of climbing further.
        assert len(delays) == 3
        assert delays[2] < delays[1]
        assert delays[2] <= policy.initial_backoff


class TestGivingUp:
    @pytest.mark.asyncio
    async def test_final_batch_reaches_watchers_before_the_terminal_error(self) -> None:
        changes = [{"id": str(UUID(int=n)), "type": "light"} for n in range(1, 5)]
        payload = json.dumps([{"type": "update", "data": changes}])

        def respond(request: httpx2.Request) -> httpx2.Response:
            return httpx2.Response(
                200,
                headers={"Content-Type": "text/event-stream"},
                content=f"data: {payload}\n\n",
            )

        events = make_events(
            ReconnectPolicy(max_retries=0), transport=httpx2.MockTransport(respond)
        )
        seen: list[int] = []
        async with (
            asyncio.timeout(2),
            managed_stream(events),
            aclosing(events.watch("light", LightEvent)) as lights,
        ):
            with pytest.raises(ConnectionError, match="exhausted"):
                async for light in lights:
                    seen.append(light.id.int)
        assert seen == [1, 2, 3, 4]

    @pytest.mark.asyncio
    async def test_wait_connected_returns_false_when_the_stream_stops(self) -> None:
        def offline(request: httpx2.Request) -> httpx2.Response:
            raise httpx2.ConnectError("offline")

        events = make_events(transport=httpx2.MockTransport(offline))
        async with asyncio.timeout(1), managed_stream(events):
            await events.start()
            waiting = asyncio.create_task(events.wait_connected())
            await asyncio.sleep(0)
            await events.stop()
            assert await waiting is False

    @pytest.mark.asyncio
    async def test_restart_waits_for_a_new_connection_after_terminal_failure(
        self,
    ) -> None:
        online = False

        async def body() -> AsyncIterator[bytes]:
            yield b": connected\n\n"
            await never_returns()

        async def respond(request: httpx2.Request) -> httpx2.Response:
            if not online:
                raise httpx2.ConnectError("offline")
            await asyncio.sleep(0)
            return httpx2.Response(
                200, headers={"Content-Type": "text/event-stream"}, content=body()
            )

        events = make_events(
            ReconnectPolicy(max_retries=0), transport=httpx2.MockTransport(respond)
        )
        async with asyncio.timeout(2), managed_stream(events):
            with pytest.raises(httpx2.ConnectError):
                await events.start(timeout_seconds=1)
            online = True
            await events.start(timeout_seconds=1)
            assert events.connected

    @pytest.mark.asyncio
    async def test_stops_retrying_when_the_bridge_rejects_the_key(self) -> None:
        events = make_events(INSTANT_RETRY)
        error = StreamAuthenticationError("rejected")

        with patch.object(
            events._stream, "run_once", new=AsyncMock(side_effect=error)
        ) as run_once:
            await events.start()

            assert events.running is False
            assert events.last_error is error
            assert run_once.await_count == 1
            await events.stop()

    @pytest.mark.asyncio
    async def test_an_unexpected_error_is_reported_once_retries_run_out(self) -> None:
        events = make_events(ReconnectPolicy(max_retries=0))
        error = RuntimeError("bug")

        with patch.object(events._stream, "run_once", new=AsyncMock(side_effect=error)):
            await events.start()

            assert events.running is False
            assert events.last_error is error
            assert events.connected is False
            await events.stop()


class TestStopping:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("stop", ["stop", "close"])
    async def test_every_stop_waits_for_the_disconnect(self, stop: str) -> None:
        bridge = OneLightBridge()
        events = bridge.events()
        async with asyncio.timeout(2):
            await events.start(timeout_seconds=1)
            bridge.may_disconnect.clear()
            first = asyncio.create_task(getattr(events, stop)())
            await bridge.disconnecting.wait()
            second = asyncio.create_task(events.stop())
            await asyncio.sleep(0)

            assert not events.running
            assert not events.connected
            assert not first.done()
            assert not second.done()
            bridge.may_disconnect.set()
            await asyncio.gather(first, second)

    @pytest.mark.asyncio
    async def test_cancelling_one_stop_does_not_interrupt_the_disconnect(self) -> None:
        bridge = OneLightBridge()
        events = bridge.events()
        async with asyncio.timeout(2):
            await events.start(timeout_seconds=1)
            bridge.may_disconnect.clear()
            cancelled = asyncio.create_task(events.stop())
            await bridge.disconnecting.wait()
            cancelled.cancel()
            with pytest.raises(asyncio.CancelledError):
                await cancelled

            stopping = asyncio.create_task(events.stop())
            await asyncio.sleep(0)
            assert not stopping.done()
            bridge.may_disconnect.set()
            await stopping


class TestRestarting:
    @pytest.mark.asyncio
    async def test_starts_during_a_stop_share_one_new_run_behind_it(self) -> None:
        bridge = OneLightBridge()
        events = bridge.events()
        async with asyncio.timeout(2), managed_stream(events):
            await events.start(timeout_seconds=1)
            bridge.may_disconnect.clear()
            stopping = asyncio.create_task(events.stop())
            await bridge.disconnecting.wait()
            restarts = asyncio.gather(
                events.start(timeout_seconds=1), events.start(timeout_seconds=1)
            )
            await asyncio.sleep(0)
            assert bridge.connections == 1
            bridge.may_disconnect.set()
            await asyncio.gather(stopping, restarts)

            assert events.connected
            assert bridge.connections == 2

    @pytest.mark.asyncio
    async def test_a_stopped_restart_still_waits_for_the_first_disconnect(self) -> None:
        bridge = OneLightBridge()
        events = bridge.events()
        async with asyncio.timeout(2), managed_stream(events):
            await events.start(timeout_seconds=1)
            bridge.may_disconnect.clear()
            first = asyncio.create_task(events.stop())
            await bridge.disconnecting.wait()
            await events.start()
            waiting = asyncio.create_task(events.wait_connected())
            await asyncio.sleep(0)
            second = asyncio.create_task(events.stop())
            assert await waiting is False
            assert not first.done()
            assert not second.done()
            bridge.may_disconnect.set()
            await asyncio.gather(first, second)
            assert bridge.connections == 1

    @pytest.mark.asyncio
    async def test_a_watch_during_a_stop_follows_the_new_run(self) -> None:
        bridge = OneLightBridge()
        events = bridge.events()
        async with (
            asyncio.timeout(2),
            managed_stream(events),
            aclosing(events.watch("light", LightEvent)) as lights,
        ):
            await events.start(timeout_seconds=1)
            bridge.may_disconnect.clear()
            stopping = asyncio.create_task(events.stop())
            await bridge.disconnecting.wait()
            change = asyncio.create_task(anext(lights))
            await asyncio.sleep(0)
            bridge.may_disconnect.set()
            await stopping
            assert (await change).id == make_light_event().id
            assert bridge.connections == 2

    def test_a_client_can_start_again_in_another_event_loop(self) -> None:
        bridge = OneLightBridge()
        events = bridge.events()

        async def connect_without_stopping() -> None:
            await events.start(timeout_seconds=1)

        asyncio.run(connect_without_stopping())
        assert not events.running
        asyncio.run(connect_without_stopping())

        assert bridge.connections == 2
