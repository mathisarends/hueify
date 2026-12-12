"""Every resource of a bridge, whatever its type."""

from pydantic import TypeAdapter

from hueify.clip.http import HttpClient
from hueify.clip.models import AnyHueResource, HueApiResponse, ResourceReference

_RESPONSE = TypeAdapter(HueApiResponse[AnyHueResource])


class Inventory:
    """Lists all resources at once and follows references between them.

    Known types arrive as their own model. Types added by newer firmware arrive
    as a ``HueResource`` that keeps the unknown fields.
    """

    def __init__(self, http: HttpClient) -> None:
        self._http = http

    async def list(self) -> HueApiResponse[AnyHueResource]:
        return await self._http.get("", _RESPONSE)

    async def get(self, reference: ResourceReference) -> HueApiResponse[AnyHueResource]:
        """Fetch the owner, child or service that another resource points to."""
        return await self._http.get(f"{reference.rtype}/{reference.rid}", _RESPONSE)
