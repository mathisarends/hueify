"""The commands that a light, a room, a zone and the whole home have in common."""

from abc import ABC, abstractmethod
from collections.abc import Sequence

from hueify.clip import models as m
from hueify.color import ColorLike
from hueify.duration import Duration, to_milliseconds
from hueify.lights.updates import light_update, xy_state

_SIGNAL_COLORS = {"on_off": 0, "on_off_color": 1, "alternating": 2, "no_signal": 0}


class LightControl(ABC):
    """Controls one light, or a whole group with one request."""

    async def on(
        self,
        *,
        brightness: float | None = None,
        color: ColorLike | None = None,
        fade: Duration | None = None,
    ) -> None:
        """Switch on and apply the given settings in one request."""
        await self._send(
            light_update(on=True, brightness=brightness, color=color, fade=fade)
        )

    async def set(
        self,
        *,
        brightness: float | None = None,
        color: ColorLike | None = None,
        fade: Duration | None = None,
    ) -> None:
        """Change settings without switching the light on or off."""
        if brightness is None and color is None:
            raise ValueError("Provide brightness or color")
        await self._send(light_update(brightness=brightness, color=color, fade=fade))

    async def off(self, *, fade: Duration | None = None) -> None:
        await self._send(light_update(on=False, fade=fade))

    async def toggle(self, *, fade: Duration | None = None) -> None:
        """Read the power state, then switch to the opposite."""
        is_on = await self._is_on()
        await self._send(light_update(on=not is_on, fade=fade))

    async def brighten(self, amount: float = 10) -> None:
        """Raise the brightness by percentage points."""
        delta = m.DimmingDelta(action=m.DimmingDeltaAction.UP, brightness_delta=amount)
        await self._send(m.LightUpdate(dimming_delta=delta))

    async def dim(self, amount: float = 10) -> None:
        """Lower the brightness by percentage points, without switching off."""
        delta = m.DimmingDelta(
            action=m.DimmingDeltaAction.DOWN, brightness_delta=amount
        )
        await self._send(m.LightUpdate(dimming_delta=delta))

    async def warmer(self, amount: int = 50) -> None:
        """Shift white light towards warm, in mirek."""
        delta = m.ColorTemperatureDelta(
            action=m.DimmingDeltaAction.UP, mirek_delta=amount
        )
        await self._send(m.LightUpdate(color_temperature_delta=delta))

    async def cooler(self, amount: int = 50) -> None:
        """Shift white light towards cool, in mirek."""
        delta = m.ColorTemperatureDelta(
            action=m.DimmingDeltaAction.DOWN, mirek_delta=amount
        )
        await self._send(m.LightUpdate(color_temperature_delta=delta))

    async def identify(self) -> None:
        """Let the light breathe once so that you can spot it."""
        await self._send(m.LightUpdate(alert=m.AlertState(action="breathe")))

    async def signal(
        self,
        signal: m.SignalName,
        *,
        duration: Duration | None = None,
        colors: Sequence[ColorLike] = (),
    ) -> None:
        """Blink for a while, then return to the previous state.

        ``on_off_color`` takes one color and ``alternating`` takes two.
        ``no_signal`` ends a running signal.
        """
        if signal not in _SIGNAL_COLORS:
            raise ValueError("Unknown signal")
        if signal != "no_signal" and duration is None:
            raise ValueError("An active signal needs a duration")
        if len(colors) != _SIGNAL_COLORS[signal]:
            raise ValueError(f"{signal} needs {_SIGNAL_COLORS[signal]} colors")
        signaling = m.SignalingUpdate(
            signal=signal,
            duration=None if duration is None else to_milliseconds(duration),
            color=[xy_state(color) for color in colors] or None,
        )
        await self._send(m.LightUpdate(signaling=signaling))

    @abstractmethod
    async def _send(self, update: m.LightUpdate) -> None:
        """Write to the light or to the grouped light of the room, zone or home."""

    @abstractmethod
    async def _is_on(self) -> bool:
        """Read the power state from the bridge."""
