from dataclasses import dataclass
from uuid import UUID

from hueify.clip import HttpClient
from hueify.clip.models import (
    Group,
    GroupCreate,
    GroupedLight,
    GroupUpdate,
    HueApiResponse,
    Light,
    LightUpdate,
    ResourceIdentifier,
    ResourceType,
    Room,
    Scene,
    Zone,
)
from hueify.errors import ResourceNotFoundError
from hueify.resources.base import ResourceId, UpdateNamespace
from hueify.resources.controls import LightCommands, Transition
from hueify.resources.grouped_lights import GroupedLightNamespace
from hueify.resources.lights import LightNamespace
from hueify.resources.scenes import SceneNamespace


@dataclass(slots=True)
class GroupServices:
    lights: LightNamespace
    scenes: SceneNamespace
    grouped_lights: GroupedLightNamespace


class GroupNamespace[TGroup: Group](
    LightCommands, UpdateNamespace[TGroup, GroupUpdate]
):
    """Shared behaviour of the room and zone endpoints.

    Light commands address the group's ``grouped_light`` service, so a room
    or zone is switched in one bridge call instead of light by light.
    """

    def __init__(
        self,
        resource_type: str,
        resource_model: type[TGroup],
        http_client: HttpClient,
        *,
        services: GroupServices | None = None,
    ) -> None:
        super().__init__(resource_type, resource_model, GroupUpdate, http_client)
        if services is None:
            services = GroupServices(
                LightNamespace(http_client),
                SceneNamespace(http_client),
                GroupedLightNamespace(http_client),
            )
        self._lights = services.lights
        self._scenes = services.scenes
        self._grouped_lights = services.grouped_lights

    async def create(self, data: GroupCreate) -> HueApiResponse[ResourceIdentifier]:
        if not isinstance(data, GroupCreate):
            raise TypeError(f"{self.resource_type}.create expects GroupCreate")
        return await self._create(data)

    async def delete(self, group_id: ResourceId) -> HueApiResponse[ResourceIdentifier]:
        return await self._delete(group_id)

    async def lights(self, group_id: ResourceId) -> list[Light]:
        group = await self.get_one(group_id)
        member_ids = {child.rid for child in group.children}
        response = await self._lights.list()
        response.raise_for_errors()
        return [
            light
            for light in response.data
            if light.id in member_ids or light.owner.rid in member_ids
        ]

    async def scenes(self, group_id: ResourceId) -> list[Scene]:
        group = await self.get_one(group_id)
        response = await self._scenes.list()
        response.raise_for_errors()
        return [scene for scene in response.data if scene.group.rid == group.id]

    async def grouped_light_id(self, group_id: ResourceId) -> UUID:
        group = await self.get_one(group_id)
        for service in group.services:
            if service.rtype is ResourceType.GROUPED_LIGHT:
                return service.rid
        raise ResourceNotFoundError(
            f"{self.resource_type} {group_id} has no grouped light service"
        )

    async def grouped_light(self, group_id: ResourceId) -> GroupedLight:
        grouped_light_id = await self.grouped_light_id(group_id)
        return await self._grouped_lights.get_one(grouped_light_id)

    async def apply(
        self, resource_id: ResourceId, update: LightUpdate
    ) -> HueApiResponse[ResourceIdentifier]:
        if not isinstance(update, LightUpdate):
            raise TypeError(f"{self.resource_type}.apply expects LightUpdate")
        grouped_light_id = await self.grouped_light_id(resource_id)
        return await self._grouped_lights.apply(grouped_light_id, update)

    async def is_on(self, resource_id: ResourceId) -> bool:
        on_state = (await self.grouped_light(resource_id)).on
        return on_state is not None and on_state.on

    async def toggle(
        self, resource_id: ResourceId, *, transition: Transition | None = None
    ) -> HueApiResponse[ResourceIdentifier]:
        grouped_light_id = await self.grouped_light_id(resource_id)
        return await self._grouped_lights.toggle(
            grouped_light_id, transition=transition
        )


class RoomNamespace(GroupNamespace[Room]):
    def __init__(
        self, http_client: HttpClient, *, services: GroupServices | None = None
    ) -> None:
        super().__init__("room", Room, http_client, services=services)


class ZoneNamespace(GroupNamespace[Zone]):
    def __init__(
        self, http_client: HttpClient, *, services: GroupServices | None = None
    ) -> None:
        super().__init__("zone", Zone, http_client, services=services)
