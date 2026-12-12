"""All lights of a bridge, or just the members of one group."""

from uuid import UUID

from hueify.clip import models as m
from hueify.handles import (
    Collection,
    Reference,
    Selection,
    exact_match,
    results,
    single,
)
from hueify.hueify import Hueify
from hueify.lights.light import Light
from hueify.lights.state import LightState


class Lights(Collection[LightState, Light, m.LightEvent]):
    def __init__(self, clip: Hueify) -> None:
        super().__init__(clip, Light)

    async def read_all(self) -> list[LightState]:
        endpoint = self._clip.lights
        lights = await results(endpoint.list())
        return [LightState.from_light(light) for light in lights]

    async def by_name(self, name: str, *, room: str | None = None) -> Light:
        if room is None:
            return await super().by_name(name)
        endpoint = self._clip.rooms
        rooms = await results(endpoint.list())
        group = exact_match(room, rooms, kind=m.ResourceType.ROOM)
        members = GroupLights(
            self._clip, group.id, kind=m.ResourceType.ROOM, group=group
        )
        return await members.by_name(name)

    async def _discover(self) -> list[Reference]:
        snapshots = await self.read_all()
        return _light_references(snapshots)


class GroupLights(Selection[LightState, Light]):
    """Only members of one group. An arbitrary ID cannot bypass the scope."""

    def __init__(
        self,
        clip: Hueify,
        group_id: UUID,
        *,
        kind: m.ResourceType,
        group: m.Group | None = None,
    ) -> None:
        super().__init__(clip, Light)
        self._group_id = group_id
        self._group_kind = kind
        self._group = group

    async def read_all(self) -> list[LightState]:
        group = self._group
        if group is None:
            if self._group_kind is m.ResourceType.ROOM:
                endpoint = self._clip.rooms
                group = await single(endpoint.get(self._group_id))
            else:
                endpoint = self._clip.zones
                group = await single(endpoint.get(self._group_id))
        members = {child.rid for child in group.children}
        endpoint = self._clip.lights
        lights = await results(endpoint.list())
        return [
            LightState.from_light(light)
            for light in lights
            if light.id in members or light.owner.rid in members
        ]

    async def _discover(self) -> list[Reference]:
        snapshots = await self.read_all()
        return _light_references(snapshots)


def _light_references(snapshots: list[LightState]) -> list[Reference]:
    return [Reference(item.id, item.name) for item in snapshots]
