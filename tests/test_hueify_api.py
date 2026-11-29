import asyncio
import ssl
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from hueify import ConnectionStatus, EventStream, Hueify, ReconnectPolicy, RetryEvent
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

        @hue.on_retry
        def broken_handler(event: RetryEvent) -> None:
            raise ValueError("observer failed")

        @hue.on_retry
        def record(event: RetryEvent) -> None:
            seen.append(event)

        with (
            patch.object(
                hue.events._stream,
                "run_once",
                side_effect=httpx.ConnectError("offline"),
            ) as connect,
            patch("hueify.sse.retry.random.uniform", return_value=0),
        ):
            async with asyncio.timeout(1):
                with pytest.raises(httpx.ConnectError, match="offline"):
                    await hue.start_stream(timeout=10)
            assert connect.await_count == limit + 1
            assert seen == [
                RetryEvent(source="sse", attempt=i, max_retries=limit, delay=0.0005)
                for i in range(1, limit + 1)
            ]
            hue.off_retry(record)
            hue.off_retry(broken_handler)
            await hue.start_stream()
            async with asyncio.timeout(1):
                await hue.events._task
            assert len(seen) == limit
            assert connect.await_count == 2 * (limit + 1)


@pytest.mark.asyncio
async def test_rest_configuration_reaches_the_http_client_and_transport_is_closed():
    class RecordingTransport(httpx.AsyncBaseTransport):
        closed = False

        async def handle_async_request(self, request):
            assert request.headers["hue-application-key"] == VALID_APP_KEY
            assert request.extensions["timeout"] == {
                "connect": 1,
                "read": 5,
                "write": 5,
                "pool": 5,
            }
            return httpx.Response(200, json={"data": [], "errors": []})

        async def aclose(self):
            self.closed = True

    transport = RecordingTransport()
    tls = ssl.create_default_context()
    with patch(
        "hueify.http.client.httpx.AsyncClient", wraps=httpx.AsyncClient
    ) as client:
        async with Hueify(
            bridge_ip=VALID_IP,
            app_key=VALID_APP_KEY,
            timeout=httpx.Timeout(5, connect=1),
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
async def test_without_explicit_credentials_falls_back_to_settings(
    monkeypatch,
) -> None:
    monkeypatch.setenv("HUE_BRIDGE_IP", VALID_IP)
    monkeypatch.setenv("HUE_APP_KEY", VALID_APP_KEY)

    hue = Hueify()

    assert hue._credentials.hue_bridge_ip == VALID_IP
    assert hue._credentials.hue_app_key == VALID_APP_KEY
    await hue.close()
