import asyncio
import random
import ssl
from unittest.mock import AsyncMock, patch

import httpx2
import pytest

from hueify import (
    ConnectionStatus,
    EventStream,
    Hueify,
    ReconnectPolicy,
    RetryEvent,
    StreamEvent,
)
from hueify.models import LightEvent, ResourceType
from hueify.resources import (
    GroupedLightNamespace,
    LightNamespace,
    RoomNamespace,
    SceneNamespace,
    ZoneNamespace,
)

VALID_IP = "192.168.1.100"
VALID_APP_KEY = "a" * 40


@pytest.mark.asyncio
@pytest.mark.parametrize("limit", [0, 3])
async def test_sse_retry_notifications_match_scheduled_retries(limit: int) -> None:
    policy = ReconnectPolicy(
        initial_backoff=0.001, max_backoff=0.001, max_retries=limit
    )
    async with Hueify(VALID_IP, VALID_APP_KEY, reconnect=policy) as hue:
        seen: list[RetryEvent] = []
        wildcard = AsyncMock()
        hue.on("*", wildcard)

        @hue.on(StreamEvent.RETRY)
        async def broken_handler(event: RetryEvent) -> None:
            raise ValueError("observer failed")

        @hue.on(StreamEvent.RETRY)
        async def record(event: RetryEvent) -> None:
            seen.append(event)

        with (
            patch.object(
                hue.events._stream,
                "run_once",
                side_effect=httpx2.ConnectError("offline"),
            ) as connect,
            patch.object(random, "uniform", return_value=0),
        ):
            async with asyncio.timeout(1):
                with pytest.raises(httpx2.ConnectError, match="offline"):
                    await hue.start_stream(timeout=10)
            assert connect.await_count == limit + 1
            assert seen == [
                RetryEvent(source="sse", attempt=i, max_retries=limit, delay=0.0005)
                for i in range(1, limit + 1)
            ]
            hue.off(StreamEvent.RETRY, record)
            hue.off(StreamEvent.RETRY, broken_handler)
            await hue.start_stream()
            async with asyncio.timeout(1):
                await hue.events._task
            assert len(seen) == limit
            assert connect.await_count == 2 * (limit + 1)
            wildcard.assert_not_awaited()


def test_retry_event_log_message():
    assert str(RetryEvent(source="sse", attempt=1, max_retries=3, delay=4.2)) == (
        "SSE: retrying 1/3 in 4.2s"
    )
    assert str(RetryEvent(source="sse", attempt=4, max_retries=None, delay=12.34)) == (
        "SSE: retrying 4 in 12.3s"
    )
    assert str(
        RetryEvent(
            source="entertainment",
            attempt=2,
            max_retries=3,
            delay=0,
            phase="server_hello",
        )
    ) == ("Entertainment: retrying 2/3 now (server_hello)")


@pytest.mark.asyncio
async def test_suspended_retry_handler_allows_reconnect_and_is_cancelled_on_close():
    policy = ReconnectPolicy(initial_backoff=0.001, max_retries=1)
    started, cancelled = asyncio.Event(), asyncio.Event()

    async def observer(event: RetryEvent) -> None:
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    async with Hueify(VALID_IP, VALID_APP_KEY, reconnect=policy) as hue:
        assert hue.on(StreamEvent.RETRY, observer) is observer
        with patch.object(
            hue.events._stream, "run_once", side_effect=httpx2.ConnectError("offline")
        ) as connect:
            async with asyncio.timeout(1):
                with pytest.raises(httpx2.ConnectError):
                    await hue.start_stream(timeout=10)
                await started.wait()
                assert connect.await_count == 2
    assert cancelled.is_set()


@pytest.mark.asyncio
async def test_rest_configuration_reaches_the_http_client_and_transport_is_closed():
    class RecordingTransport(httpx2.AsyncBaseTransport):
        closed = False

        async def handle_async_request(self, request):
            assert request.headers["hue-application-key"] == VALID_APP_KEY
            assert request.extensions["timeout"] == {
                "connect": 1,
                "read": 5,
                "write": 5,
                "pool": 5,
            }
            return httpx2.Response(200, json={"data": [], "errors": []})

        async def aclose(self):
            self.closed = True

    transport = RecordingTransport()
    tls = ssl.create_default_context()
    with patch.object(httpx2, "AsyncClient", wraps=httpx2.AsyncClient) as client:
        async with Hueify(
            bridge_ip=VALID_IP,
            app_key=VALID_APP_KEY,
            timeout=httpx2.Timeout(5, connect=1),
            verify_ssl=tls,
            transport=transport,
        ) as hue:
            assert (await hue.lights.list()).data == []

    assert client.call_args.kwargs["verify"] is tls
    assert transport.closed


async def _never_returns() -> None:
    """Stand in for the real stream, which runs until it is cancelled."""
    await asyncio.Event().wait()


def _patched_stream(hue: Hueify) -> AsyncMock:
    return patch.object(
        hue.events._stream,
        "run_once",
        new_callable=AsyncMock,
        side_effect=_never_returns,
    )


@pytest.mark.asyncio
async def test_exposes_lighting_and_extended_resource_namespaces() -> None:
    hue = Hueify(bridge_ip=VALID_IP, app_key=VALID_APP_KEY)
    try:
        assert isinstance(hue.lights, LightNamespace)
        assert isinstance(hue.rooms, RoomNamespace)
        assert isinstance(hue.zones, ZoneNamespace)
        assert isinstance(hue.scenes, SceneNamespace)
        assert isinstance(hue.events, EventStream)
        assert isinstance(hue.grouped_lights, GroupedLightNamespace)
        assert hue.grouped_lights.resource_type == "grouped_light"
        assert hue.geolocations.resource_type == "geolocation"
    finally:
        await hue.close()


@pytest.mark.asyncio
async def test_lights_rooms_and_zones_share_one_command_surface() -> None:
    hue = Hueify(bridge_ip=VALID_IP, app_key=VALID_APP_KEY)
    commands = {
        "turn_on",
        "turn_off",
        "toggle",
        "is_on",
        "set_brightness",
        "brighten",
        "dim",
        "set_rgb",
        "set_hex",
        "set_color_temperature",
        "set_state",
        "identify",
        "apply",
    }
    try:
        for namespace in (hue.lights, hue.rooms, hue.zones):
            missing = {name for name in commands if not hasattr(namespace, name)}
            assert not missing, f"{namespace.resource_type} is missing {missing}"
    finally:
        await hue.close()


@pytest.mark.asyncio
async def test_context_manager_does_not_start_event_stream() -> None:
    hue = Hueify(bridge_ip=VALID_IP, app_key=VALID_APP_KEY)

    with _patched_stream(hue) as run_once:
        async with hue:
            assert hue.events.running is False

    run_once.assert_not_awaited()


@pytest.mark.asyncio
async def test_start_stream_and_stop_stream_drive_the_event_stream() -> None:
    hue = Hueify(bridge_ip=VALID_IP, app_key=VALID_APP_KEY)

    with _patched_stream(hue):
        async with hue:
            await hue.start_stream()
            assert hue.events.running is True

            await hue.stop_stream()
            assert hue.events.running is False


@pytest.mark.asyncio
async def test_starting_the_stream_twice_keeps_one_connection() -> None:
    hue = Hueify(bridge_ip=VALID_IP, app_key=VALID_APP_KEY)

    with _patched_stream(hue) as run_once:
        async with hue:
            await hue.start_stream()
            await hue.start_stream()

    assert run_once.await_count == 1


@pytest.mark.asyncio
async def test_leaving_the_context_manager_stops_a_started_stream() -> None:
    hue = Hueify(bridge_ip=VALID_IP, app_key=VALID_APP_KEY)

    with _patched_stream(hue):
        async with hue:
            await hue.start_stream()

    assert hue.events.running is False
    assert hue.events.connected is False


@pytest.mark.asyncio
async def test_start_stream_can_wait_for_the_first_connection() -> None:
    hue = Hueify(bridge_ip=VALID_IP, app_key=VALID_APP_KEY)

    with _patched_stream(hue):
        async with hue:
            with pytest.raises(TimeoutError):
                await hue.start_stream(timeout=0.05)

            assert hue.events.running is True


@pytest.mark.asyncio
async def test_on_connection_change_is_reexposed_on_hueify() -> None:
    hue = Hueify(bridge_ip=VALID_IP, app_key=VALID_APP_KEY)
    seen: list[bool] = []

    @hue.on_connection_change
    async def on_connection(status: ConnectionStatus) -> None:
        seen.append(status.connected)

    await hue.events._connection.opened()
    hue.off_connection_change(on_connection)
    await hue.events._connection.closed()
    await hue.close()

    assert seen == [True]


@pytest.mark.asyncio
async def test_on_decorator_is_reexposed_on_hueify() -> None:
    hue = Hueify(bridge_ip=VALID_IP, app_key=VALID_APP_KEY)
    received: list[LightEvent] = []

    @hue.on(ResourceType.LIGHT)
    async def on_light(event: LightEvent) -> None:
        received.append(event)

    event = LightEvent(
        id="00000000-0000-0000-0000-000000000001",
        type=ResourceType.LIGHT,
    )
    await hue.events._bus.dispatch(event)
    await hue.close()

    assert received == [event]


@pytest.mark.asyncio
async def test_off_is_reexposed_on_hueify_and_stops_further_dispatches() -> None:
    hue = Hueify(bridge_ip=VALID_IP, app_key=VALID_APP_KEY)
    received: list[LightEvent] = []

    async def on_light(event: LightEvent) -> None:
        received.append(event)

    hue.on(ResourceType.LIGHT, on_light)
    hue.off(ResourceType.LIGHT, on_light)

    event = LightEvent(
        id="00000000-0000-0000-0000-000000000001",
        type=ResourceType.LIGHT,
    )
    await hue.events._bus.dispatch(event)
    await hue.close()

    assert received == []


@pytest.mark.asyncio
@pytest.mark.parametrize("explicit_ip", [None, "192.168.1.10"])
async def test_bridge_requests_use_settings_for_missing_credentials(
    monkeypatch,
    explicit_ip: str | None,
) -> None:
    monkeypatch.setenv("HUE_BRIDGE_IP", VALID_IP)
    monkeypatch.setenv("HUE_APP_KEY", VALID_APP_KEY)
    requests = []

    def respond(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(200, json={"data": []})

    async with Hueify(
        bridge_ip=explicit_ip, transport=httpx2.MockTransport(respond)
    ) as hue:
        await hue.lights.list()

    [request] = requests
    assert request.url.host == (explicit_ip or VALID_IP)
    assert request.headers["hue-application-key"] == VALID_APP_KEY
