"""One light: its state, capabilities and effects."""

from collections.abc import Sequence
from typing import Literal

from hueify.clip import models as m
from hueify.color import ColorLike
from hueify.duration import Duration, to_milliseconds
from hueify.handles import Handle, results, single, write
from hueify.lights.control import LightControl
from hueify.lights.state import LightCapabilities, LightState
from hueify.lights.updates import color_state, temperature_state, xy_state

type GradientMode = Literal[
    "interpolated_palette", "interpolated_palette_mirrored", "random_pixelated"
]
type PowerupPreset = Literal["safety", "powerfail", "last_on_state"]

_POWERUP_PRESETS = {"safety", "powerfail", "last_on_state"}
_UNREACHABLE = {"disconnected", "connectivity_issue"}


class Light(Handle[m.LightEvent], LightControl):
    """A single light."""

    kind = m.ResourceType.LIGHT
    event_model = m.LightEvent

    async def read(self, *, include_reachability: bool = False) -> LightState:
        """Fetch the current state.

        Reachability costs a second request, because the bridge reports it for
        the device and not for the light.
        """
        light = await self._fetch()
        reachable = await self._is_reachable(light) if include_reachability else None
        return LightState.from_light(light, reachable=reachable)

    async def capabilities(self) -> LightCapabilities:
        light = await self._fetch()
        return LightCapabilities.from_light(light)

    async def effect(
        self, effect: str, *, color: ColorLike | None = None, speed: float | None = None
    ) -> None:
        """Switch on with an effect such as ``"candle"``, at a speed from 0 to 1.

        ``hue.clip.lights.get(light.id)`` lists the effects of a light under
        ``effects_v2``.
        """
        parameters = None
        if color is not None or speed is not None:
            parameters = m.EffectParameters(
                color=color_state(color),
                color_temperature=temperature_state(color),
                speed=speed,
            )
        action = m.EffectAction(effect=effect, parameters=parameters)
        await self._send(
            m.LightUpdate(
                on=m.OnState(on=True), effects_v2=m.EffectsV2Update(action=action)
            )
        )

    async def stop_effect(self) -> None:
        action = m.EffectAction(effect="no_effect")
        await self._send(m.LightUpdate(effects_v2=m.EffectsV2Update(action=action)))

    async def timed_effect(self, effect: str, *, duration: Duration) -> None:
        """Switch on with an effect that ends by itself, such as ``"sunrise"``."""
        timed = m.TimedEffectsState(effect=effect, duration=to_milliseconds(duration))
        await self._send(m.LightUpdate(on=m.OnState(on=True), timed_effects=timed))

    async def stop_timed_effect(self) -> None:
        timed = m.TimedEffectsState(effect="no_effect")
        await self._send(m.LightUpdate(timed_effects=timed))

    async def gradient(
        self, colors: Sequence[ColorLike], *, mode: GradientMode | None = None
    ) -> None:
        """Switch on and spread two to five colors along a light strip."""
        if not 2 <= len(colors) <= 5:
            raise ValueError("A gradient needs between 2 and 5 color points")
        points = [m.GradientPoint(color=xy_state(color)) for color in colors]
        gradient = m.GradientUpdate(points=points, mode=mode)
        await self._send(m.LightUpdate(on=m.OnState(on=True), gradient=gradient))

    async def set_powerup(self, preset: PowerupPreset) -> None:
        """Choose what the light does when its power comes back.

        Write a ``custom`` preset with its settings through ``hue.clip.lights``.
        """
        if preset not in _POWERUP_PRESETS:
            raise ValueError(f"Unknown powerup preset: {preset!r}")
        await self._send(m.LightUpdate(powerup=m.PowerupState(preset=preset)))

    async def _send(self, update: m.LightUpdate) -> None:
        await write(self._clip.lights.update(self.id, update))

    async def _is_on(self) -> bool:
        light = await self._fetch()
        return light.on.on

    async def _fetch(self) -> m.Light:
        return await single(self._clip.lights.get(self.id))

    async def _is_reachable(self, light: m.Light) -> bool | None:
        connections = await results(self._clip.zigbee_connectivity.list())
        for connection in connections:
            if connection.owner is not None and connection.owner.rid == light.owner.rid:
                if connection.status == "connected":
                    return True
                return False if connection.status in _UNREACHABLE else None
        return None
