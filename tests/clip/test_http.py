import json
from collections.abc import AsyncIterator
from unittest.mock import AsyncMock, Mock
from uuid import UUID

import httpx2
import pytest
import pytest_asyncio
from pydantic import TypeAdapter, ValidationError

from hueify.clip.http import HttpClient
from hueify.clip.models import HueApiResponse, Light, LightUpdate, OnState, ResourceType
from hueify.credentials import HueBridgeCredentials

VALID_IP = "192.168.1.100"
VALID_APP_KEY = "a" * 40


@pytest.fixture
def credentials() -> HueBridgeCredentials:
    return HueBridgeCredentials(HUE_BRIDGE_IP=VALID_IP, HUE_APP_KEY=VALID_APP_KEY)


@pytest.fixture
def respond() -> Mock:
    return Mock(return_value=httpx2.Response(200, json=write_response()))


@pytest_asyncio.fixture
async def http_client(
    credentials: HueBridgeCredentials, respond: Mock
) -> AsyncIterator[HttpClient]:
    async with HttpClient(
        credentials, transport=httpx2.MockTransport(respond)
    ) as client:
        yield client


def light_response() -> dict:
    return {
        "errors": [],
        "data": [
            {
                "id": str(UUID(int=1)),
                "type": "light",
                "owner": {"rid": str(UUID(int=2)), "rtype": "device"},
                "metadata": {"name": "Desk", "archetype": "table_shade"},
                "on": {"on": True},
                "new_hue_field": {"preserved": True},
            }
        ],
    }


def write_response(resource_type: ResourceType = ResourceType.LIGHT) -> dict:
    return {
        "errors": [],
        "data": [{"rid": str(UUID(int=1)), "rtype": resource_type.value}],
    }


@pytest.mark.asyncio
async def test_base_url_and_headers(http_client: HttpClient, respond: Mock) -> None:
    respond.return_value = httpx2.Response(200, json=light_response())
    await http_client.get("", TypeAdapter(HueApiResponse[Light]))

    request = respond.call_args.args[0]
    assert str(request.url) == f"https://{VALID_IP}/clip/v2/resource"
    assert request.headers["hue-application-key"] == VALID_APP_KEY
    assert request.headers["Content-Type"] == "application/json"


@pytest.mark.asyncio
async def test_get_returns_typed_resource_and_preserves_extra_fields(
    http_client: HttpClient,
    respond: Mock,
) -> None:
    respond.return_value = httpx2.Response(200, json=light_response())

    result = await http_client.get("light/id", TypeAdapter(HueApiResponse[Light]))

    assert isinstance(result.data[0], Light)
    assert result.data[0].model_extra == {"new_hue_field": {"preserved": True}}
    request = respond.call_args.args[0]
    assert request.method == "GET"
    assert request.headers["hue-application-key"] == VALID_APP_KEY
    assert request.url.path == "/clip/v2/resource/light/id"


@pytest.mark.asyncio
async def test_get_raises_on_http_error(http_client: HttpClient, respond: Mock) -> None:
    respond.return_value = httpx2.Response(404)

    with pytest.raises(httpx2.HTTPStatusError) as caught:
        await http_client.get("light/missing", TypeAdapter(HueApiResponse[Light]))

    assert caught.value.response.status_code == 404


@pytest.mark.asyncio
async def test_put_serializes_typed_request_and_returns_typed_identifiers(
    http_client: HttpClient,
    respond: Mock,
) -> None:
    update = LightUpdate(on=OnState(on=True))

    result = await http_client.put("light/id", update)

    request = respond.call_args.args[0]
    assert request.method == "PUT"
    assert json.loads(request.content) == {"on": {"on": True}}
    assert result.data[0].rtype is ResourceType.LIGHT


@pytest.mark.asyncio
async def test_post_uses_collection_endpoint(
    http_client: HttpClient, respond: Mock
) -> None:
    update = LightUpdate(on=OnState(on=True))
    await http_client.post("light", update)

    request = respond.call_args.args[0]
    assert request.method == "POST"
    assert request.url.path == "/clip/v2/resource/light"


@pytest.mark.asyncio
async def test_delete_returns_typed_identifiers(
    http_client: HttpClient, respond: Mock
) -> None:
    result = await http_client.delete("light/id")

    assert respond.call_args.args[0].method == "DELETE"
    assert result.data[0].rtype is ResourceType.LIGHT


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["get", "post", "put", "delete"])
@pytest.mark.parametrize(
    ("status", "body", "error"),
    [
        (200, b"not-json", ValidationError),
        (200, b"null", ValidationError),
        (200, b'{"data":[{}]}', ValidationError),
        (500, b"not-json", httpx2.HTTPStatusError),
    ],
)
async def test_invalid_responses_are_rejected_before_returning_data(
    http_client: HttpClient,
    respond: Mock,
    *,
    method: str,
    status: int,
    body: bytes,
    error: type[Exception],
) -> None:
    respond.return_value = httpx2.Response(status, content=body)
    args = []
    if method == "get":
        args.append(TypeAdapter(HueApiResponse[Light]))
    elif method != "delete":
        args.append(LightUpdate(on=OnState(on=True)))

    with pytest.raises(error):
        await getattr(http_client, method)("light", *args)


@pytest.mark.asyncio
async def test_context_manager_closes_client(
    credentials: HueBridgeCredentials,
) -> None:
    transport = AsyncMock(spec=httpx2.AsyncBaseTransport)
    async with HttpClient(credentials, transport=transport):
        transport.aclose.assert_not_awaited()

    assert transport.aclose.await_count == 1
