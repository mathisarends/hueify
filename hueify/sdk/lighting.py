"""Common light commands and light-specific state and effects."""

from abc import ABC, abstractmethod
from uuid import UUID

from hueify import models as m
from hueify.hueify import Hueify
from hueify.resources import LightCommands, LightNamespace, Transition
from hueify.sdk.collections import Collection, Handle, Reference, Selection, exact_match
from hueify.sdk.colors import Color
from hueify.sdk.operations import results, single, write
from hueify.sdk.state import LightCapabilities, LightState


class LightControl(ABC):
    """The same command surface on a light, a room and a zone."""

    @property
    @abstractmethod
    def _commands(self) -> LightCommands:
        """Return the CLIP endpoint that handles this target."""

    @abstractmethod
    async def _target_id(self) -> UUID:
        """Resolve the light or grouped light to address."""

    async def on(
        self,
        *,
        brightness: float | None = None,
        color: Color | None = None,
        fade: Transition | None = None,
    ) -> None:
        """Switch on and send all supplied settings in one write."""
        await self._set(on=True, brightness=brightness, color=color, fade=fade)

    async def set(
        self,
        *,
        brightness: float | None = None,
        color: Color | None = None,
        fade: Transition | None = None,
    ) -> None:
        """Leave power out of the request, even for zero brightness."""
        if brightness is None and color is None:
            raise ValueError("Provide brightness or color")
        await self._set(on=None, brightness=brightness, color=color, fade=fade)

    async def off(self, *, fade: Transition | None = None) -> None:
        target = await self._target_id()
        await write(self._commands.turn_off(target, transition=fade))

    async def toggle(self, *, fade: Transition | None = None) -> None:
        target = await self._target_id()
        # Read through the SDK boundary so HTTP and partial errors stop the write.
        is_on = await self._is_on(target)
        await write(self._commands.set_state(target, on=not is_on, transition=fade))

    async def dim(self, amount: float = 10) -> None:
        target = await self._target_id()
        await write(self._commands.dim(target, by=amount))

    async def brighten(self, amount: float = 10) -> None:
        target = await self._target_id()
        await write(self._commands.brighten(target, by=amount))

    async def warmer(self, amount: int = 50) -> None:
        target = await self._target_id()
        await write(self._commands.warmer(target, by=amount))

    async def cooler(self, amount: int = 50) -> None:
        target = await self._target_id()
        await write(self._commands.cooler(target, by=amount))

    async def identify(self) -> None:
        target = await self._target_id()
        await write(self._commands.identify(target))

    @abstractmethod
    async def _is_on(self, target: UUID) -> bool:
        """Read the actual power state immediately before toggling."""

    async def _set(
        self,
        *,
        on: bool | None,
        brightness: float | None,
        color: Color | None,
        fade: Transition | None,
    ) -> None:
        target = await self._target_id()
        await write(
            self._commands.set_state(
                target,
                on=on,
                brightness=brightness,
                color=color.coordinates if color is not None else None,
                mirek=color.mirek if color is not None else None,
                transition=fade,
            )
        )


class Light(Handle[m.LightEvent], LightControl):
    kind = m.ResourceType.LIGHT
    event_model = m.LightEvent

    async def read(self, *, include_reachability: bool = False) -> LightState:
        """Fetch current state. Optionally join Zigbee status by device ID."""
        light = await single(self._commands.get(self.id))
        reachable = None
        if include_reachability:
            endpoint = self._clip.zigbee_connectivity
            connections = await results(endpoint.list())
            for connection in connections:
                if (
                    connection.owner is not None
                    and connection.owner.rid == light.owner.rid
                ):
                    if connection.status in {
                        "connected",
                        "disconnected",
                        "connectivity_issue",
                    }:
                        reachable = connection.status == "connected"
                    break
        return LightState.from_light(light, reachable=reachable)

    async def capabilities(self) -> LightCapabilities:
        light = await single(self._commands.get(self.id))
        return LightCapabilities.from_light(light)

    async def effect(
        self, effect: str, *, color: Color | None = None, speed: float | None = None
    ) -> None:
        kelvin = (
            color.value if color is not None and isinstance(color.value, int) else None
        )
        await write(
            self._commands.set_effect(
                self.id,
                effect,
                speed=speed,
                kelvin=kelvin,
                color=color.coordinates if color is not None else None,
            )
        )

    async def stop_effect(self) -> None:
        await write(self._commands.stop_effect(self.id))

    @property
    def _commands(self) -> LightNamespace:
        return self._clip.lights

    async def _target_id(self) -> UUID:
        return self.id

    async def _is_on(self, target: UUID) -> bool:
        light = await single(self._commands.get(target))
        return light.on.on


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
