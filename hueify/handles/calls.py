"""Convert transport and CLIP failures at the high-level SDK boundary."""

from collections.abc import Awaitable

import httpx2
from pydantic import BaseModel

from hueify.clip.models import HueApiError, HueApiResponse, ResourceIdentifier
from hueify.errors import (
    AuthenticationError,
    BridgeConnectionError,
    BridgeError,
    PartialFailureError,
    ResourceNotFoundError,
)


async def results[T: BaseModel](request: Awaitable[HueApiResponse[T]]) -> list[T]:
    try:
        response = await request
    except httpx2.HTTPStatusError as error:
        status = error.response.status_code
        if status in {401, 403}:
            raise AuthenticationError(
                "The bridge rejected the application key"
            ) from error
        if status == 404:
            raise ResourceNotFoundError(
                f"Unknown resource: {error.request.url.path}"
            ) from error
        raise BridgeError([HueApiError(description=str(error))]) from error
    except httpx2.RequestError as error:
        raise BridgeConnectionError(str(error)) from error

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
