"""One lighting color, expressed either as CIE xy or as a white point."""

from dataclasses import dataclass
from typing import Self

from hueify.color import NAMED_COLORS, hex_to_rgb, kelvin_to_mirek, rgb_to_xy
from hueify.models import ColorXY


@dataclass(frozen=True, slots=True)
class Color:
    """A CIE coordinate or a temperature in kelvin. Use the named constructors."""

    value: ColorXY | int

    def __post_init__(self) -> None:
        if not isinstance(self.value, ColorXY) and not _positive_kelvin(self.value):
            raise ValueError("A color needs CIE xy coordinates or positive kelvin")

    @classmethod
    def rgb(cls, red: int, green: int, blue: int) -> Self:
        if any(type(channel) is not int for channel in (red, green, blue)):
            raise ValueError("RGB channels must be integers")
        return cls(rgb_to_xy((red, green, blue)))

    @classmethod
    def hex(cls, value: str) -> Self:
        return cls(rgb_to_xy(hex_to_rgb(value)))

    @classmethod
    def named(cls, name: str) -> Self:
        key = name.strip().casefold().replace(" ", "_").replace("-", "_")
        if key not in NAMED_COLORS:
            raise ValueError(f"Unknown color name {name!r}")
        return cls(rgb_to_xy(NAMED_COLORS[key]))

    @classmethod
    def xy(cls, x: float, y: float) -> Self:
        return cls(ColorXY(x=x, y=y))

    @classmethod
    def kelvin(cls, value: int) -> Self:
        return cls(value)

    @property
    def coordinates(self) -> ColorXY | None:
        return self.value if isinstance(self.value, ColorXY) else None

    @property
    def mirek(self) -> int | None:
        return kelvin_to_mirek(self.value) if isinstance(self.value, int) else None


def _positive_kelvin(value: int) -> bool:
    return type(value) is int and value > 0
