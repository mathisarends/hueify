from urllib.parse import quote
from uuid import UUID

from pydantic import TypeAdapter

from hueify.clip.http import HttpClient
from hueify.clip.models import (
    HueApiResponse,
    HueModel,
    HueResource,
    ResourceIdentifier,
)

type ResourceId = UUID | str


class Endpoint[R: HueResource]:
    def __init__(self, http: HttpClient, kind: str, model: type[R]) -> None:
        self.kind = kind
        self._http = http
        self._response = TypeAdapter(HueApiResponse[model])  # ty: ignore[invalid-type-form]

    async def list(self) -> HueApiResponse[R]:
        return await self._http.get(self.kind, self._response)

    async def get(self, resource_id: ResourceId) -> HueApiResponse[R]:
        return await self._http.get(self._path(resource_id), self._response)

    def _path(self, resource_id: ResourceId) -> str:
        return f"{self.kind}/{quote(str(resource_id), safe='')}"


class WritableEndpoint[R: HueResource, U: HueModel](Endpoint[R]):
    def __init__(
        self, http: HttpClient, kind: str, model: type[R], *, update: type[U]
    ) -> None:
        super().__init__(http, kind, model)
        self._update_model = update

    async def update(
        self, resource_id: ResourceId, data: U
    ) -> HueApiResponse[ResourceIdentifier]:
        _require_exact(data, self._update_model, f"{self.kind}.update")
        return await self._http.put(self._path(resource_id), data)


class DeletableEndpoint[R: HueResource, U: HueModel](WritableEndpoint[R, U]):
    async def delete(
        self, resource_id: ResourceId
    ) -> HueApiResponse[ResourceIdentifier]:
        return await self._http.delete(self._path(resource_id))


class ManagedEndpoint[R: HueResource, U: HueModel, C: HueModel](
    DeletableEndpoint[R, U]
):
    def __init__(
        self,
        http: HttpClient,
        kind: str,
        model: type[R],
        *,
        update: type[U],
        create: type[C],
    ) -> None:
        super().__init__(http, kind, model, update=update)
        self._create_model = create

    async def create(self, data: C) -> HueApiResponse[ResourceIdentifier]:
        _require_exact(data, self._create_model, f"{self.kind}.create")
        return await self._http.post(self.kind, data)


def _require_exact(data: HueModel, model: type[HueModel], operation: str) -> None:
    if type(data) is not model:
        raise TypeError(f"{operation} expects {model.__name__}")
