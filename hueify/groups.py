"""Rooms, zones and the whole home: lights that the bridge switches together."""

from __future__ import annotations

import builtins
from abc import abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Self
from uuid import UUID

from hueify.clip import ClipClient, Endpoint, ResourceId
from hueify.clip import models as m
from hueify.color import Color
from hueify.duration import Duration
from hueify.errors import ResourceNotFoundError, UnsupportedCapabilityError
from hueify.handles import (
    Collection,
    Handle,
    Observable,
    exact_match,
    results,
    single,
    write,
)
from hueify.lights import GroupLights, LightControl, shown_color
from hueify.scenes import GroupScenes


@dataclass(frozen=True, slots=True)
class GroupState:
    """What the lights of a group show together. Empty groups report ``None``."""

    id: UUID
    name: str
    is_on: bool | None = None
    brightness: float | None = None
    color: Color | None = None

    @classmethod
    def from_group(cls, group: m.Group, light: m.GroupedLight | None) -> Self:
        if light is None:
            return cls(id=group.id, name=group.name)
        return cls(
            id=group.id,
            name=group.name,
            is_on=light.is_on,
            brightness=light.brightness,
            color=shown_color(light),
        )


class _SharedLightControl(LightControl):
    """Sends commands to a grouped light and looks up its ID at most once."""

    _clip: ClipClient
    _grouped_light_id: UUID | None

    @abstractmethod
    async def _find_light(self) -> UUID:
        """Ask the bridge for the grouped light, or raise if there is none."""

    async def _send(self, update: m.LightUpdate) -> None:
        light_id = await self._resolve_light()
        await write(self._clip.grouped_lights.update(light_id, update))

    async def _is_on(self) -> bool:
        light_id = await self._resolve_light()
        light = await self._fetch_light(light_id)
        return light.is_on is True

    async def _fetch_light(self, light_id: UUID) -> m.GroupedLight:
        return await single(self._clip.grouped_lights.get(light_id))

    async def _resolve_light(self) -> UUID:
        if self._grouped_light_id is None:
            self._grouped_light_id = await self._find_light()
        return self._grouped_light_id


class Home(_SharedLightControl):
    """Every light of the bridge, switched with one request.

    This includes lights that belong to no room. The first command asks the
    bridge for the service that all lights share.
    """

    def __init__(self, clip: ClipClient) -> None:
        self._clip = clip
        self._grouped_light_id = None

    async def _find_light(self) -> UUID:
        home = await single(self._clip.bridge_homes.list())
        return _require_grouped_light(home, "The home")


class Group[G: m.Group, E: m.HueEvent](Handle[E], _SharedLightControl):
    """A set of lights that the bridge switches with one request.

    The bridge keeps the shared light in a service of its own. A handle from a
    lookup knows it already; one from ``by_id`` asks once, before the first
    command.
    """

    def __init__(
        self,
        clip: ClipClient,
        resource_id: UUID,
        name: str | None = None,
        *,
        grouped_light_id: UUID | None = None,
    ) -> None:
        super().__init__(clip, resource_id, name)
        self.lights = GroupLights(clip, self._fetch)
        self.scenes = GroupScenes(clip, resource_id)
        self._grouped_light_id = grouped_light_id

    async def read(self) -> GroupState:
        group = await self._fetch()
        light_id = _find_grouped_light(group)
        self._grouped_light_id = light_id
        light = await self._fetch_light(light_id) if light_id is not None else None
        return GroupState.from_group(group, light)

    async def activate_scene(
        self,
        name: str,
        *,
        brightness: float | None = None,
        fade: Duration | None = None,
        dynamic: bool = False,
    ) -> None:
        """Find a scene of this group by name and show it."""
        scene = await self.scenes.by_name(name)
        await scene.activate(brightness=brightness, fade=fade, dynamic=dynamic)

    @property
    @abstractmethod
    def _endpoint(self) -> Endpoint[G]:
        """The endpoint that lists the members and services of this group."""

    async def _find_light(self) -> UUID:
        group = await self._fetch()
        return _require_grouped_light(group, group.name)

    async def _fetch(self) -> G:
        return await single(self._endpoint.get(self.id))


class Room(Group[m.Room, m.RoomEvent]):
    """A place. Every device belongs to one room at most.

    ``watch`` reports changes to the room itself, such as a new name. Use
    ``room.lights.watch()`` to follow its lights.
    """

    kind = m.ResourceType.ROOM
    event_model = m.RoomEvent

    @property
    def _endpoint(self) -> Endpoint[m.Room]:
        return self._clip.rooms


class Zone(Group[m.Zone, m.ZoneEvent]):
    """Any combination of lights, across rooms.

    ``watch`` reports changes to the zone itself, such as a new name. Use
    ``zone.lights.watch()`` to follow its lights.
    """

    kind = m.ResourceType.ZONE
    event_model = m.ZoneEvent

    @property
    def _endpoint(self) -> Endpoint[m.Zone]:
        return self._clip.zones


class Groups(Observable[m.GroupEvent]):
    """All rooms and zones, with rooms first."""

    def __init__(self, clip: ClipClient) -> None:
        super().__init__(clip.events, "*", m.GroupEvent)
        self._clip = clip

    async def list(self) -> builtins.list[Room | Zone]:
        groups = await self._fetch()
        return [self._handle(group) for group in groups]

    async def read_all(self) -> builtins.list[GroupState]:
        groups = await self._fetch()
        return await _read_states(self._clip, groups)

    async def by_name(self, name: str) -> Room | Zone:
        """Find a name that is unique across rooms and zones."""
        groups = await self._fetch()
        group = exact_match(name, groups, kind="group")
        return self._handle(group)

    async def by_id(self, resource_id: ResourceId) -> Room | Zone:
        """Resolve the kind of a group ID before returning its handle."""
        wanted = UUID(str(resource_id))
        for group in await self._fetch():
            if group.id == wanted:
                return self._handle(group)
        raise ResourceNotFoundError(f"No room or zone with ID {wanted}")

    async def _fetch(self) -> builtins.list[m.Room | m.Zone]:
        rooms = await results(self._clip.rooms.list())
        zones = await results(self._clip.zones.list())
        return [*rooms, *zones]

    def _handle(self, group: m.Room | m.Zone) -> Room | Zone:
        handle = Room if isinstance(group, m.Room) else Zone
        return _make_handle(self._clip, handle, group)


class _Groups[H: Group, G: m.Group, E: m.HueEvent](Collection[H, GroupState, E]):
    def __init__(
        self, clip: ClipClient, handle: type[H], endpoint: Endpoint[G]
    ) -> None:
        super().__init__(clip, handle)
        self._endpoint = endpoint

    async def list(self) -> builtins.list[H]:
        groups = await results(self._endpoint.list())
        return [_make_handle(self._clip, self._handle, group) for group in groups]

    async def read_all(self) -> builtins.list[GroupState]:
        groups = await results(self._endpoint.list())
        return await _read_states(self._clip, groups)


class Rooms(_Groups[Room, m.Room, m.RoomEvent]):
    """All rooms of the bridge."""

    def __init__(self, clip: ClipClient) -> None:
        super().__init__(clip, Room, clip.rooms)


class Zones(_Groups[Zone, m.Zone, m.ZoneEvent]):
    """All zones of the bridge."""

    def __init__(self, clip: ClipClient) -> None:
        super().__init__(clip, Zone, clip.zones)


def _make_handle[H: Group](clip: ClipClient, handle: type[H], group: m.Group) -> H:
    return handle(
        clip, group.id, group.name, grouped_light_id=_find_grouped_light(group)
    )


async def _read_states(clip: ClipClient, groups: Sequence[m.Group]) -> list[GroupState]:
    lights = await results(clip.grouped_lights.list())
    by_id = {light.id: light for light in lights}
    return [
        GroupState.from_group(group, by_id.get(_find_grouped_light(group)))
        for group in groups
    ]


def _find_grouped_light(group: m.Group | m.BridgeHome) -> UUID | None:
    for service in group.services:
        if service.rtype is m.ResourceType.GROUPED_LIGHT:
            return service.rid
    return None


def _require_grouped_light(group: m.Group | m.BridgeHome, name: str) -> UUID:
    light_id = _find_grouped_light(group)
    if light_id is None:
        raise UnsupportedCapabilityError(f"{name} has no lights to control")
    return light_id
