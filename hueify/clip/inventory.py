from pydantic import TypeAdapter

from hueify.clip.http import HttpClient
from hueify.clip.models import AnyHueResource, HueApiResponse, ResourceReference

_RESPONSE_ADAPTER = TypeAdapter(HueApiResponse[AnyHueResource])


class Inventory:
    def __init__(self, http: HttpClient) -> None:
        self._http = http

    async def list(self) -> HueApiResponse[AnyHueResource]:
        return await self._http.get("", _RESPONSE_ADAPTER)

    async def get(self, reference: ResourceReference) -> HueApiResponse[AnyHueResource]:
        return await self._http.get(
            f"{reference.rtype}/{reference.rid}", _RESPONSE_ADAPTER
        )
