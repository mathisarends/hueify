"""Translate colors and durations into the payloads of the light service."""

from hueify.clip import models as m
from hueify.color import ColorLike, to_color
from hueify.duration import Duration, to_milliseconds


def light_update(
    *,
    on: bool | None = None,
    brightness: float | None = None,
    color: ColorLike | None = None,
    fade: Duration | None = None,
) -> m.LightUpdate:
    """Send only what the caller set. The light keeps everything else."""
    return m.LightUpdate(
        on=None if on is None else m.OnState(on=on),
        dimming=None if brightness is None else m.DimmingState(brightness=brightness),
        color=color_state(color),
        color_temperature=temperature_state(color),
        dynamics=(
            None if fade is None else m.DynamicsState(duration=to_milliseconds(fade))
        ),
    )


def color_state(color: ColorLike | None) -> m.ColorState | None:
    """The coordinate of a color, or nothing for white light."""
    if color is None or to_color(color).kelvin is not None:
        return None
    return xy_state(color)


def temperature_state(color: ColorLike | None) -> m.ColorTemperatureState | None:
    """The temperature of white light, or nothing for a color."""
    if color is None or to_color(color).kelvin is None:
        return None
    return m.ColorTemperatureState(mirek=to_color(color).mirek)


def xy_state(color: ColorLike) -> m.ColorState:
    """The coordinate of any color, for services that know no temperature."""
    return m.ColorState(xy=to_color(color).xy)
