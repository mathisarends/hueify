"""Lighting snapshots contain no client and never perform I/O."""

from dataclasses import dataclass
from typing import Self
from uuid import UUID

from hueify import models as m
from hueify.color import mirek_to_kelvin
from hueify.sdk.colors import Color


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
            color=_color(light),
            reachable=reachable,
            capabilities=LightCapabilities.from_light(light),
        )


@dataclass(frozen=True, slots=True)
class GroupState:
    id: UUID
    name: str
    is_on: bool | None
    brightness: float | None
    color: Color | None

    @classmethod
    def from_service(cls, group: m.Group, service: m.GroupedLight) -> Self:
        return cls(
            id=group.id,
            name=group.name,
            is_on=service.is_on,
            brightness=service.brightness,
            color=_color(service),
        )


def _color(light: m.Light | m.GroupedLight) -> Color | None:
    white = light.color_temperature
    if white is not None and white.mirek is not None and white.mirek_valid is not False:
        return Color.kelvin(mirek_to_kelvin(white.mirek))
    return Color(light.xy) if light.xy is not None else None
