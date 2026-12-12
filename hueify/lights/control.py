"""The commands a light, a room and a zone have in common."""

from abc import ABC, abstractmethod
from uuid import UUID

from hueify.color import Color
from hueify.handles import write
from hueify.resources import LightCommands, Transition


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
