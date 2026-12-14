"""One color type, and the arithmetic between RGB, kelvin and CIE xy."""

from dataclasses import dataclass
from typing import Self

from hueify.clip import ColorXY

# Colors and frames accept plain RGB triples from callers.
type RGBChannels[T] = tuple[
    T, T, T
]  # smelt: ignore[modeling/anonymous-tuple-record] -- Public tuple input.
type RGB = RGBChannels[int]
type ColorLike = Color | ColorXY | RGB | str

NAMED_COLORS: dict[str, RGB] = {
    "black": (0, 0, 0),
    "white": (255, 255, 255),
    "red": (255, 0, 0),
    "green": (0, 255, 0),
    "blue": (0, 0, 255),
    "yellow": (255, 255, 0),
    "cyan": (0, 255, 255),
    "magenta": (255, 0, 255),
    "orange": (255, 165, 0),
    "pink": (255, 105, 180),
    "purple": (128, 0, 128),
    "violet": (138, 43, 226),
    "turquoise": (64, 224, 208),
    "lime": (50, 205, 50),
    "gold": (255, 215, 0),
    "warm_white": (255, 180, 107),
    "cool_white": (212, 235, 255),
}

# The bridge accepts white temperatures between 6500 and 2000 kelvin.
_MIREK_MINIMUM = 153
_MIREK_MAXIMUM = 500


@dataclass(frozen=True, slots=True)
class Color:
    """What a light shows: a CIE coordinate, and the temperature if it is white.

    Build one with a ``from_`` constructor. A color carries no brightness, so
    dark RGB values keep their hue and lose their darkness.
    """

    xy: ColorXY
    kelvin: int | None = None

    def __post_init__(self) -> None:
        if self.kelvin is not None:
            _validate_temperature(self.kelvin, "kelvin")

    @classmethod
    def from_rgb(cls, red: int, green: int, blue: int) -> Self:
        """Read channels from 0 to 255, not fractions."""
        return cls(_rgb_to_xy((red, green, blue)))

    @classmethod
    def from_hex(cls, value: str) -> Self:
        """Read ``#rgb`` or ``#rrggbb``, with or without the hash."""
        return cls(_rgb_to_xy(_parse_hex(value)))

    @classmethod
    def from_name(cls, name: str) -> Self:
        """Look up one of ``NAMED_COLORS``, such as ``"warm white"``."""
        rgb = _find_name(name)
        if rgb is None:
            raise ValueError(f"Unknown color name {name!r}")
        return cls(_rgb_to_xy(rgb))

    @classmethod
    def from_xy(cls, x: float, y: float) -> Self:
        return cls(ColorXY(x=x, y=y))

    @classmethod
    def from_kelvin(cls, kelvin: int) -> Self:
        """White light, from warm (2000) to cool (6500)."""
        _validate_temperature(kelvin, "kelvin")
        return cls(_kelvin_to_xy(kelvin), kelvin)

    @classmethod
    def from_mirek(cls, mirek: int) -> Self:
        """White light in the unit of the bridge, one million divided by kelvin."""
        _validate_temperature(mirek, "mirek")
        return cls.from_kelvin(round(1_000_000 / mirek))

    @property
    def mirek(self) -> int | None:
        """The temperature in the range the bridge accepts, if this is white."""
        if self.kelvin is None:
            return None
        mirek = round(1_000_000 / self.kelvin)
        return max(_MIREK_MINIMUM, min(mirek, _MIREK_MAXIMUM))

    @property
    def rgb(self) -> RGB:
        """The screen color at full brightness."""
        return _xy_to_rgb(self.xy)

    @property
    def hex(self) -> str:
        red, green, blue = self.rgb
        return f"#{red:02x}{green:02x}{blue:02x}"


def to_color(color: ColorLike) -> Color:
    if isinstance(color, Color):
        return color
    if isinstance(color, ColorXY):
        return Color(color)
    return Color(_rgb_to_xy(to_rgb(color)))


def to_rgb(color: ColorLike) -> RGB:
    """Resolve a color to RGB. Values given as RGB stay exact."""
    if isinstance(color, str):
        return _parse_text(color)
    if isinstance(color, Color):
        return color.rgb
    if isinstance(color, ColorXY):
        return _xy_to_rgb(color)
    return _validated_rgb(color)


def _rgb_to_xy(rgb: RGB) -> ColorXY:
    red, green, blue = (_gamma_expand(channel / 255) for channel in _validated_rgb(rgb))

    x = red * 0.649926 + green * 0.103455 + blue * 0.197109
    y = red * 0.234327 + green * 0.743075 + blue * 0.022598
    z = green * 0.053077 + blue * 1.035763

    total = x + y + z
    if total == 0:
        return ColorXY(x=0.0, y=0.0)
    return ColorXY(x=round(x / total, 4), y=round(y / total, 4))


def _xy_to_rgb(xy: ColorXY) -> RGB:
    if xy.y == 0:
        return (0, 0, 0)

    x = xy.x / xy.y
    z = (1 - xy.x - xy.y) / xy.y

    red = x * 1.656492 - 0.354851 - z * 0.255038
    green = -x * 0.707196 + 1.655397 + z * 0.036152
    blue = x * 0.051713 - 0.121364 + z * 1.011530

    channels = [_gamma_compress(channel) for channel in (red, green, blue)]
    peak = max(1.0, *channels)
    red_out, green_out, blue_out = (
        round(max(0.0, channel / peak) * 255) for channel in channels
    )
    return (red_out, green_out, blue_out)


def _validate_temperature(value: int, unit: str) -> None:
    if type(value) is not int or value <= 0:
        raise ValueError(f"A temperature needs positive {unit}, got {value!r}")


def _kelvin_to_xy(kelvin: int) -> ColorXY:
    """Approximate the Planckian locus with the cubic splines of Kim et al."""
    t = 1000 / max(1667, min(kelvin, 25_000))
    if t >= 0.25:
        x = -0.2661239 * t**3 - 0.2343589 * t**2 + 0.8776956 * t + 0.179910
    else:
        x = -3.0258469 * t**3 + 2.1070379 * t**2 + 0.2226347 * t + 0.240390

    if kelvin <= 2222:
        y = -1.1063814 * x**3 - 1.34811020 * x**2 + 2.18555832 * x - 0.20219683
    elif kelvin <= 4000:
        y = -0.9549476 * x**3 - 1.37418593 * x**2 + 2.09137015 * x - 0.16748867
    else:
        y = 3.0817580 * x**3 - 5.87338670 * x**2 + 3.75112997 * x - 0.37001483
    return ColorXY(x=round(x, 4), y=round(y, 4))


def _parse_text(text: str) -> RGB:
    named = _find_name(text)
    if named is not None:
        return named
    try:
        return _parse_hex(text)
    except ValueError as error:
        if text.strip().startswith("#"):
            raise
        raise ValueError(
            f"Unknown color {text!r}: expected a hex string like '#ff8800', "
            f"an (r, g, b) tuple or one of {', '.join(sorted(NAMED_COLORS))}"
        ) from error


def _find_name(name: str) -> RGB | None:
    key = name.strip().casefold().replace(" ", "_").replace("-", "_")
    return NAMED_COLORS.get(key)


def _parse_hex(text: str) -> RGB:
    digits = text.strip().removeprefix("#")
    if len(digits) == 3:
        digits = "".join(digit * 2 for digit in digits)
    if len(digits) != 6:
        raise ValueError(f"Invalid hex color {text!r}: expected '#rgb' or '#rrggbb'")
    try:
        red, green, blue = bytes.fromhex(digits)
    except ValueError as error:
        raise ValueError(f"Invalid hex color {text!r}") from error
    return (red, green, blue)


def _validated_rgb(rgb: RGB) -> RGB:
    if any(type(channel) is not int for channel in rgb):
        raise ValueError("RGB channels must be integers")
    if len(rgb) != 3 or any(not 0 <= channel <= 255 for channel in rgb):
        raise ValueError(f"Invalid RGB color {rgb!r}: expected three values in 0-255")
    return rgb


def _gamma_expand(channel: float) -> float:
    if channel > 0.04045:
        return ((channel + 0.055) / 1.055) ** 2.4
    return channel / 12.92


def _gamma_compress(channel: float) -> float:
    if channel <= 0.0031308:
        return 12.92 * channel
    return 1.055 * channel ** (1 / 2.4) - 0.055
