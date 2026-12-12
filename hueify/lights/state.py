"""Snapshots of a light. They hold plain values and never talk to the bridge."""

from dataclasses import dataclass
from typing import Self
from uuid import UUID

from hueify.clip import models as m
from hueify.color import Color


@dataclass(frozen=True, slots=True)
class LightCapabilities:
    supports_brightness: bool
    supports_color: bool
    supports_temperature: bool
    supports_effects: bool
    supports_gradient: bool

    @classmethod
    def from_light(cls, light: m.Light) -> Self:
        return cls(
            supports_brightness=light.dimming is not None,
            supports_color=light.color is not None,
            supports_temperature=light.color_temperature is not None,
            supports_effects=light.effects_v2 is not None or light.effects is not None,
            supports_gradient=light.gradient is not None,
        )


@dataclass(frozen=True, slots=True)
class LightState:
    id: UUID
    name: str
    is_on: bool
    brightness: float | None
    color: Color | None
    reachable: bool | None
    capabilities: LightCapabilities

    @classmethod
    def from_light(cls, light: m.Light, *, reachable: bool | None = None) -> Self:
        return cls(
            id=light.id,
            name=light.name,
            is_on=light.on.on,
            brightness=light.brightness,
            color=shown_color(light),
            reachable=reachable,
            capabilities=LightCapabilities.from_light(light),
        )


def shown_color(light: m.Light | m.GroupedLight) -> Color | None:
    """Prefer the white temperature: the bridge reports a coordinate for both modes."""
    white = light.color_temperature
    if white is not None and white.mirek is not None and white.mirek_valid is not False:
        return Color.from_mirek(white.mirek)
    return Color(light.xy) if light.xy is not None else None
