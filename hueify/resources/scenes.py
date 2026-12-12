from uuid import UUID

from hueify.http import HttpClient
from hueify.models import (
    DimmingState,
    HueApiResponse,
    ResourceIdentifier,
    Scene,
    SceneAction,
    SceneCreate,
    SceneRecall,
    SceneRecallRequest,
    SceneUpdate,
)
from hueify.resources.base import ResourceId, UpdateNamespace
from hueify.resources.controls import Transition, transition_to_milliseconds


class SceneNamespace(UpdateNamespace[Scene, SceneUpdate]):
    def __init__(self, http_client: HttpClient) -> None:
        super().__init__("scene", Scene, SceneUpdate, http_client)

    async def find_by_name(
        self, name: str, *, fuzzy: bool = True, group_id: ResourceId | None = None
    ) -> Scene:
        group_id = UUID(str(group_id)) if group_id is not None else None
        response = await self.list()
        response.raise_for_errors()
        resources = response.data
        if group_id is not None:
            resources = [scene for scene in resources if scene.group.rid == group_id]
        return self._find_by_name(name, resources, fuzzy=fuzzy)

    async def create(self, data: SceneCreate) -> HueApiResponse[ResourceIdentifier]:
        if not isinstance(data, SceneCreate):
            raise TypeError("scene.create expects SceneCreate")
        return await self._create(data)

    async def update(
        self, scene_id: ResourceId, data: SceneUpdate
    ) -> HueApiResponse[ResourceIdentifier]:
        return await super().update(scene_id, data)

    async def delete(self, scene_id: ResourceId) -> HueApiResponse[ResourceIdentifier]:
        return await self._delete(scene_id)

    async def recall(
        self,
        scene_id: ResourceId,
        request: SceneRecallRequest | None = None,
    ) -> HueApiResponse[ResourceIdentifier]:
        if request is None:
            request = SceneRecallRequest()
        elif not isinstance(request, SceneRecallRequest):
            raise TypeError("scene.recall expects SceneRecallRequest")
        return await self._http_client.put(self._resource_path(scene_id), request)

    async def activate(
        self,
        scene_id: ResourceId,
        *,
        brightness: float | None = None,
        transition: Transition | None = None,
        dynamic: bool = False,
    ) -> HueApiResponse[ResourceIdentifier]:
        return await self.recall(
            scene_id,
            SceneRecallRequest(
                recall=SceneRecall(
                    action=(
                        SceneAction.DYNAMIC_PALETTE if dynamic else SceneAction.ACTIVE
                    ),
                    duration=(
                        None
                        if transition is None
                        else transition_to_milliseconds(transition)
                    ),
                    dimming=(
                        None
                        if brightness is None
                        else DimmingState(brightness=brightness)
                    ),
                )
            ),
        )
