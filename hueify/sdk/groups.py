"""Room and zone membership, scene selection and grouped-light addressing."""

from uuid import UUID

from hueify import models as m
from hueify.errors import UnsupportedCapabilityError
from hueify.hueify import Hueify
from hueify.resources import GroupedLightNamespace, Transition
from hueify.sdk.collections import Collection, Handle, Reference
from hueify.sdk.lighting import GroupLights, LightControl
from hueify.sdk.operations import results, single
from hueify.sdk.scenes import GroupScenes
from hueify.sdk.state import GroupState


class Group[E: m.HueEvent](Handle[E], LightControl):
    def __init__(self, clip: Hueify, reference: Reference) -> None:
        super().__init__(clip, reference)
        self.lights = GroupLights(clip, reference.id, kind=self.kind)
        self.scenes = GroupScenes(clip, reference.id)
        self._service = reference.grouped_light_id

    async def read(self) -> GroupState:
        group = await self._metadata()
        target = _required_service(group)
        self._service = target
        service = await single(self._commands.get(target))
        return GroupState.from_service(group, service)

    async def activate_scene(
        self,
        name: str,
        *,
        brightness: float | None = None,
        fade: Transition | None = None,
        dynamic: bool = False,
    ) -> None:
        scene = await self.scenes.by_name(name)
        await scene.activate(brightness=brightness, fade=fade, dynamic=dynamic)

    @property
    def _commands(self) -> GroupedLightNamespace:
        return self._clip.grouped_lights

    async def _target_id(self) -> UUID:
        if self._service is None:
            group = await self._metadata()
            self._service = _required_service(group)
        return self._service

    async def _metadata(self) -> m.Group:
        if self.kind is m.ResourceType.ROOM:
            endpoint = self._clip.rooms
            return await single(endpoint.get(self.id))
        endpoint = self._clip.zones
        return await single(endpoint.get(self.id))

    async def _is_on(self, target: UUID) -> bool:
        service = await single(self._commands.get(target))
        return service.is_on is True


class Room(Group[m.RoomEvent]):
    kind = m.ResourceType.ROOM
    event_model = m.RoomEvent


class Zone(Group[m.ZoneEvent]):
    kind = m.ResourceType.ZONE
    event_model = m.ZoneEvent


class Groups[G: Group, E: m.HueEvent](Collection[GroupState, G, E]):
    async def read_all(self) -> list[GroupState]:
        groups = await self._groups()
        endpoint = self._clip.grouped_lights
        services = await results(endpoint.list())
        by_id = {service.id: service for service in services}
        states = []
        for group in groups:
            target = _service_id(group)
            service = by_id.get(target) if target is not None else None
            if service is None:
                states.append(GroupState(group.id, group.name, None, None, None))
            else:
                states.append(GroupState.from_service(group, service))
        return states

    async def _discover(self) -> list[Reference]:
        groups = await self._groups()
        return [Reference(group.id, group.name, _service_id(group)) for group in groups]

    async def _groups(self) -> list[m.Room] | list[m.Zone]:
        if self._handle.kind is m.ResourceType.ROOM:
            endpoint = self._clip.rooms
            return await results(endpoint.list())
        endpoint = self._clip.zones
        return await results(endpoint.list())


def _service_id(group: m.Group) -> UUID | None:
    return next(
        (
            ref.rid
            for ref in group.services
            if ref.rtype is m.ResourceType.GROUPED_LIGHT
        ),
        None,
    )


def _required_service(group: m.Group) -> UUID:
    service = _service_id(group)
    if service is None:
        raise UnsupportedCapabilityError(f"{group.name} has no grouped light service")
    return service
