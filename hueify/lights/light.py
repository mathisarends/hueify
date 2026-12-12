"""One light: its state, capabilities and effects."""

from uuid import UUID

from hueify.clip import models as m
from hueify.color import Color
from hueify.handles import Handle, results, single, write
from hueify.lights.control import LightControl
from hueify.lights.state import LightCapabilities, LightState
from hueify.resources import LightNamespace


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
