"""Send a CLIP request and turn every kind of failure into a Hueify error."""

from collections.abc import Awaitable, Generator
from contextlib import contextmanager

import httpx2
from pydantic import BaseModel

from hueify.clip.models import HueApiError, HueApiResponse, ResourceIdentifier
from hueify.errors import (
    AuthenticationError,
    BridgeConnectionError,
    BridgeError,
    HueifyError,
    PartialFailureError,
    ResourceNotFoundError,
)


@contextmanager
def translated_errors() -> Generator[None]:
    try:
        yield
    except httpx2.HTTPStatusError as error:
        raise _from_status(error) from error
    except httpx2.RequestError as error:
        raise BridgeConnectionError(str(error)) from error


async def results[T: BaseModel](request: Awaitable[HueApiResponse[T]]) -> list[T]:
    with translated_errors():
        response = await request

    if response.errors:
        if response.data:
            raise PartialFailureError(response.errors, response.data)
        raise BridgeError(response.errors)
    return response.data


async def single[T: BaseModel](request: Awaitable[HueApiResponse[T]]) -> T:
    items = await results(request)
    if not items:
        raise ResourceNotFoundError("The bridge returned no matching resource")
    return items[0]


async def write(request: Awaitable[HueApiResponse[ResourceIdentifier]]) -> None:
    await results(request)


def _from_status(error: httpx2.HTTPStatusError) -> HueifyError:
    status = error.response.status_code
    if status in {401, 403}:
        return AuthenticationError("The bridge rejected the application key")
    if status == 404:
        return ResourceNotFoundError(f"Unknown resource: {error.request.url.path}")
    return BridgeError([HueApiError(description=str(error))])
