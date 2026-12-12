from unittest.mock import AsyncMock, patch

import httpx2
import pytest

from hueify.onboarding.discovery import DiscoveredBridge, discover_bridges


def response_with(payload: list, status: int = 200) -> httpx2.Response:
    return httpx2.Response(
        status,
        json=payload,
        request=httpx2.Request("GET", "https://discovery.meethue.com/"),
    )


@pytest.mark.asyncio
async def test_discover_bridges_returns_typed_bridges() -> None:
    payload = [{"id": "abc123", "internalipaddress": "192.168.1.50"}]
    with patch.object(httpx2.AsyncClient, "get", new_callable=AsyncMock) as get:
        get.return_value = response_with(payload)

        bridges = await discover_bridges()

    assert bridges == [DiscoveredBridge(id="abc123", internalipaddress="192.168.1.50")]
    assert get.await_args.args[0] == "https://discovery.meethue.com/"


@pytest.mark.asyncio
async def test_discover_bridges_raises_when_none_are_found() -> None:
    with patch.object(httpx2.AsyncClient, "get", new_callable=AsyncMock) as get:
        get.return_value = response_with([])

        with pytest.raises(RuntimeError, match="No Hue Bridge found"):
            await discover_bridges()


@pytest.mark.asyncio
async def test_discover_bridges_propagates_http_errors() -> None:
    response = response_with([], status=503)
    with patch.object(httpx2.AsyncClient, "get", new_callable=AsyncMock) as get:
        get.return_value = response

        with pytest.raises(httpx2.HTTPStatusError):
            await discover_bridges()
