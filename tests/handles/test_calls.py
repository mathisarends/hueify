from uuid import UUID

import httpx2
import pytest

from hueify import (
    AuthenticationError,
    BridgeConnectionError,
    BridgeError,
    Hue,
    HueifyError,
    PartialFailureError,
    ResourceNotFoundError,
)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "error"),
    [
        (401, AuthenticationError),
        (403, AuthenticationError),
        (404, ResourceNotFoundError),
        (500, BridgeError),
    ],
)
async def test_http_errors_keep_cause(
    hue: Hue, wire, status: int, error: type[HueifyError]
) -> None:
    wire.replies.append(httpx2.Response(status))
    with pytest.raises(error) as caught:
        await hue.lights.read_all()
    assert isinstance(caught.value.__cause__, httpx2.HTTPStatusError)


@pytest.mark.asyncio
async def test_an_empty_answer_means_the_resource_is_gone(hue: Hue, wire) -> None:
    wire.send()
    with pytest.raises(ResourceNotFoundError, match="no matching resource"):
        await hue.lights.by_id(UUID(int=4)).read()


@pytest.mark.asyncio
async def test_transport_failure_keeps_cause(hue: Hue, wire) -> None:
    wire.replies.append(httpx2.ConnectError("offline"))
    with pytest.raises(BridgeConnectionError, match="offline") as caught:
        await hue.scenes.list()
    assert isinstance(caught.value.__cause__, httpx2.ConnectError)


@pytest.mark.asyncio
async def test_partial_read_never_triggers_a_write(hue: Hue, wire, lamp) -> None:
    desk = hue.lights.by_id(lamp["id"])
    wire.send(lamp, error="partial")
    with pytest.raises(PartialFailureError) as caught:
        await desk.toggle()
    assert caught.value.errors[0].description == "partial"
    assert len(caught.value.data) == 1
    assert wire.methods == ["GET"]


@pytest.mark.asyncio
async def test_command_surfaces_errors_even_after_http_success(hue: Hue, wire) -> None:
    light = hue.lights.by_id(UUID(int=4))
    wire.send(error="unavailable")
    with pytest.raises(BridgeError, match="unavailable") as caught:
        await light.off()
    assert caught.value.errors[0].description == "unavailable"
    wire.send({"rid": str(light.id), "rtype": "light"}, error="partial")
    with pytest.raises(PartialFailureError) as partial:
        await light.on()
    assert len(partial.value.data) == 1
