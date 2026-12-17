import asyncio
import json
import time
from collections.abc import AsyncIterator
from contextlib import aclosing
from dataclasses import dataclass, field
from unittest.mock import patch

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
from tests.clip.events.streams import (
    ScriptedBridge,
    managed_stream,
    never_answer,
    never_returns,
    open_then_fail,
    refuse,
    reject_key,
    stay_open,
)

INSTANT_RETRY = ReconnectPolicy(initial_backoff=0.001, max_backoff=0.001)
NO_RETRY_WITHIN_A_TEST = ReconnectPolicy(
    initial_backoff=60, max_backoff=60, max_retries=0
)


class _ReplayedMonotonicClock:
    def __init__(self, readings: list[float]) -> None:
        self._readings = readings
        self._index = 0

    def __call__(self) -> float:
        reading = self._readings[min(self._index, len(self._readings) - 1)]
        self._index += 1
        return reading


class _ModuleWithOverrides:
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


def scripted_events(
    bridge: ScriptedBridge, policy: ReconnectPolicy | None = None
) -> EventStream:
    return make_events(policy, transport=bridge.transport())


async def close_and_read_reported_retries(
    events: EventStream, retries: Watch[RetryEvent]
) -> list[RetryEvent]:
    await events.close()
    return [retry async for retry in retries]


def make_light_event() -> LightEvent:
    return LightEvent(
        id="00000000-0000-0000-0000-000000000001",
        type=ResourceType.LIGHT,
    )


@dataclass(slots=True)
class OneLightBridge:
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


class _RedirectedToLocalBridge(httpx2.AsyncBaseTransport):
    def __init__(self, port: int) -> None:
        self._port = port
        self._transport = httpx2.AsyncHTTPTransport()

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        request.url = request.url.copy_with(
            scheme="http", host="127.0.0.1", port=self._port
        )
        return await self._transport.handle_async_request(request)

    async def aclose(self) -> None:
        await self._transport.aclose()


class TestStartWithTimeout:
    @pytest.mark.asyncio
    async def test_falsy_policy_still_stops_after_the_requested_limit(self) -> None:
        class NoRetries(ReconnectPolicy):
            def __bool__(self) -> bool:
                return False

        bridge = ScriptedBridge([refuse(httpx2.ConnectError("offline"))])
        events = scripted_events(bridge, NoRetries(max_retries=0))
        async with managed_stream(events):
            with pytest.raises(httpx2.ConnectError, match="offline"):
                await events.start(timeout_seconds=1)
            assert not events.running
            assert bridge.connections == 1

    @pytest.mark.asyncio
    async def test_waiting_in_vain_raises_but_keeps_the_stream_trying(self) -> None:
        events = scripted_events(ScriptedBridge([never_answer]), INSTANT_RETRY)

        with pytest.raises(TimeoutError):
            await events.start(timeout_seconds=0.05)

        assert events.running is True
        await events.stop()

    @pytest.mark.asyncio
    async def test_terminal_authentication_failure_interrupts_startup_wait(
        self,
    ) -> None:
        events = scripted_events(ScriptedBridge([reject_key]), INSTANT_RETRY)

        with pytest.raises(StreamAuthenticationError, match="HTTP 401"):
            async with asyncio.timeout(1):
                await events.start(timeout_seconds=30)

        assert not events.running
        await events.stop()

    @pytest.mark.asyncio
    async def test_retryable_failure_allows_startup_to_wait_for_recovery(self) -> None:
        bridge = ScriptedBridge([refuse(httpx2.ConnectError("refused")), stay_open()])
        events = scripted_events(bridge, INSTANT_RETRY)

        async with managed_stream(events):
            await events.start(timeout_seconds=1)
            assert events.connected
            assert events.last_error is None
            assert bridge.connections == 2

    @pytest.mark.asyncio
    async def test_startup_timeout_reports_retryable_error_and_allows_recovery(
        self,
    ) -> None:
        error = httpx2.ConnectError("refused")
        allow_connection = asyncio.Event()
        bridge = ScriptedBridge([refuse(error), stay_open(after=allow_connection)])
        events = scripted_events(bridge, INSTANT_RETRY)

        async with managed_stream(events):
            with pytest.raises(httpx2.ConnectError) as caught:
                await events.start(timeout_seconds=0.05)

            assert caught.value is error
            assert events.running
            allow_connection.set()
            assert await events.wait_connected(timeout_seconds=1)


class TestReconnecting:
    @pytest.mark.asyncio
    async def test_a_quiet_stream_is_reopened_at_once_without_backoff_or_retry(
        self,
    ) -> None:
        reopened = asyncio.Event()
        bridge = ScriptedBridge(
            [
                open_then_fail(httpx2.ReadTimeout("no data")),
                stay_open(answered=reopened),
            ]
        )
        events = scripted_events(bridge, NO_RETRY_WITHIN_A_TEST)

        async with asyncio.timeout(1), events.watch_retries() as retries:
            await events.start()
            await reopened.wait()
            assert events.running
            assert events.last_error is None
            assert await close_and_read_reported_retries(events, retries) == []

    @pytest.mark.asyncio
    async def test_a_silent_bridge_is_probed_over_a_real_connection(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        connections = 0
        reopened = asyncio.Event()

        async def greet_and_hold_the_socket_silently(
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
            await reader.read()
            writer.close()

        monkeypatch.setenv("NO_PROXY", "*")
        server = await asyncio.start_server(
            greet_and_hold_the_socket_silently, "127.0.0.1", 0
        )
        async with server:
            port = server.sockets[0].getsockname()[1]
            policy = ReconnectPolicy(
                read_timeout_seconds=0.2,
                initial_backoff=60,
                max_backoff=60,
                max_retries=0,
            )
            local_bridge = _RedirectedToLocalBridge(port)
            events = make_events(policy, transport=local_bridge)
            async with asyncio.timeout(4), events.watch_retries() as retries:
                await events.start(timeout_seconds=2)
                await reopened.wait()

                assert events.running
                assert events.last_error is None
                assert await close_and_read_reported_retries(events, retries) == []
            await local_bridge.aclose()

    @pytest.mark.asyncio
    async def test_a_read_timeout_before_the_stream_opened_counts_as_a_failure(
        self,
    ) -> None:
        error = httpx2.ReadTimeout("no response")
        bridge = ScriptedBridge([refuse(error), never_answer])
        events = scripted_events(bridge, INSTANT_RETRY)

        async with asyncio.timeout(1), events.watch_retries() as retries:
            await events.start()
            while bridge.connections < 2:
                await asyncio.sleep(0)
            assert events.last_error is error
            retried = await close_and_read_reported_retries(events, retries)
        assert [event.attempt for event in retried] == [1]

    @pytest.mark.asyncio
    async def test_recovers_from_an_error_nobody_anticipated(self) -> None:
        bridge = ScriptedBridge([refuse(RuntimeError("bug")), stay_open()])
        events = scripted_events(bridge, INSTANT_RETRY)

        await events.start()

        assert await events.wait_connected(timeout_seconds=1) is True
        assert events.running
        assert bridge.connections == 2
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
            retried = await close_and_read_reported_retries(events, retries)

        assert attempts == 4
        assert [event.attempt for event in retried] == [1, 2, 1]
        assert all(event.max_retries is None for event in retried)


class TestBackoffReset:
    @pytest.mark.asyncio
    async def test_a_healthy_connection_drops_the_next_delay_back_to_the_start(
        self,
    ) -> None:
        policy = ReconnectPolicy(
            initial_backoff=0.01,
            max_backoff=1.0,
            backoff_factor=10.0,
            healthy_after=0.05,
        )
        reached_fourth_attempt = asyncio.Event()
        bridge = ScriptedBridge(
            [
                refuse(httpx2.ConnectError("refused")),
                refuse(httpx2.ConnectError("refused")),
                refuse(httpx2.ReadError("reset")),
                stay_open(answered=reached_fourth_attempt),
            ]
        )
        events = scripted_events(bridge, policy)
        backoff_delays: list[float] = []
        real_sleep = asyncio.sleep

        async def record_backoff_delays(delay: float) -> None:
            if delay > 0:
                backoff_delays.append(delay)
            await real_sleep(0)

        short_attempts = [0, 0.001, 1, 1.001]
        healthy_attempt = [2, 102]
        clock = _ReplayedMonotonicClock([*short_attempts, *healthy_attempt, 100])

        with (
            patch.object(
                stream, "time", new=_ModuleWithOverrides(time, monotonic=clock)
            ),
            patch.object(
                stream,
                "asyncio",
                new=_ModuleWithOverrides(asyncio, sleep=record_backoff_delays),
            ),
        ):
            await events.start()
            await asyncio.wait_for(reached_fourth_attempt.wait(), timeout=1)
            await events.stop()

        climbed, after_climb, after_reset = backoff_delays
        assert after_climb > climbed
        assert after_reset < after_climb
        assert after_reset <= policy.initial_backoff


class TestGivingUp:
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
    async def test_an_unexpected_error_is_reported_once_retries_run_out(self) -> None:
        error = RuntimeError("bug")
        events = scripted_events(
            ScriptedBridge([refuse(error)]), ReconnectPolicy(max_retries=0)
        )

        await events.start()

        assert await events.wait_connected(timeout_seconds=1) is False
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
