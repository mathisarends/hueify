import ssl
from unittest.mock import patch

import httpx2
import pytest

from hueify import ReconnectPolicy
from hueify.clip import ClipClient
from hueify.credentials import HueBridgeCredentials

CREDENTIALS = HueBridgeCredentials(HUE_BRIDGE_IP="192.0.2.1", HUE_APP_KEY="a" * 40)


class RecordingTransport(httpx2.AsyncBaseTransport):
    def __init__(self) -> None:
        self.requests: list[httpx2.Request] = []
        self.closed = False

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        return httpx2.Response(200, json={"data": []})

    async def aclose(self) -> None:
        self.closed = True


@pytest.mark.asyncio
async def test_connection_settings_reach_every_request() -> None:
    transport = RecordingTransport()
    tls = ssl.create_default_context()

    with patch.object(httpx2, "AsyncClient", wraps=httpx2.AsyncClient) as factory:
        async with ClipClient(
            CREDENTIALS,
            timeout=httpx2.Timeout(5, connect=1),
            verify_ssl=tls,
            transport=transport,
        ) as clip:
            await clip.lights.list()

    (request,) = transport.requests
    assert request.url.scheme == "https"
    assert request.url.host == "192.0.2.1"
    assert request.headers["hue-application-key"] == "a" * 40
    assert request.extensions["timeout"]["connect"] == 1
    assert request.extensions["timeout"]["read"] == 5
    assert factory.call_args.kwargs["verify"] is tls


@pytest.mark.asyncio
async def test_closing_ends_the_event_stream_and_the_connection() -> None:
    transport = RecordingTransport()
    policy = ReconnectPolicy(initial_backoff=60, max_backoff=60)
    clip = ClipClient(CREDENTIALS, reconnect=policy, transport=transport)

    with patch.object(
        clip.events._stream, "run_once", side_effect=httpx2.ConnectError("offline")
    ):
        await clip.events.start()
        assert clip.events.running
        await clip.close()

    assert not clip.events.running
    assert transport.closed


@pytest.mark.asyncio
async def test_one_transport_serves_rest_and_every_event_connection() -> None:
    transport = RecordingTransport()
    policy = ReconnectPolicy(initial_backoff=0.001, max_backoff=0.001, max_retries=2)

    async with ClipClient(CREDENTIALS, reconnect=policy, transport=transport) as clip:
        # The recorded reply is no event stream, so each attempt fails.
        with pytest.raises(httpx2.SSEError):
            await clip.events.start(timeout_seconds=1)
        assert not clip.events.running
        assert not transport.closed
        await clip.lights.list()

    events = "/eventstream/clip/v2"
    paths = [request.url.path for request in transport.requests]
    assert paths == [events, events, events, "/clip/v2/resource/light"]
    assert transport.closed
