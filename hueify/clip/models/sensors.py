"""Motion, climate, contact and button services."""

from datetime import datetime
from typing import Literal

from pydantic import Field

from hueify.clip.models.base import (
    EnabledRequest,
    HueModel,
    HueRequest,
    Milliseconds,
    OwnedEvent,
    OwnedResource,
    ResourceType,
)


class MotionReport(HueModel):
    changed: datetime | None = None
    motion: bool | None = None


class MotionState(HueModel):
    motion: bool | None = None
    motion_valid: bool | None = None
    motion_report: MotionReport | None = None

    @property
    def detected(self) -> bool | None:
        if self.motion_report is not None:
            return self.motion_report.motion
        return self.motion if self.motion_valid is not False else None


class MotionSensitivity(HueModel):
    sensitivity: int | None = Field(default=None, ge=0)
    sensitivity_max: int | None = Field(default=None, ge=0)
    status: str | None = None


class MotionSensitivityUpdate(HueRequest):
    sensitivity: int = Field(ge=0)


class MotionStateMixin:
    motion: MotionState | None

    @property
    def detected(self) -> bool | None:
        return self.motion.detected if self.motion else None


class Motion(OwnedResource, MotionStateMixin):
    type: Literal[ResourceType.MOTION] = ResourceType.MOTION
    enabled: bool | None = None
    motion: MotionState | None = None
    sensitivity: MotionSensitivity | None = None


class MotionUpdate(EnabledRequest):
    sensitivity: MotionSensitivityUpdate | None = None


class CameraMotion(OwnedResource):
    type: Literal[ResourceType.CAMERA_MOTION] = ResourceType.CAMERA_MOTION
    enabled: bool | None = None
    motion: MotionState | None = None


class GroupedMotion(OwnedResource):
    type: Literal[ResourceType.GROUPED_MOTION] = ResourceType.GROUPED_MOTION
    motion: MotionState | None = None


class TemperatureReport(HueModel):
    changed: datetime | None = None
    temperature: float | None = None


class TemperatureState(HueModel):
    temperature: float | None = None
    temperature_valid: bool | None = None
    temperature_report: TemperatureReport | None = None


class TemperatureStateMixin:
    temperature: TemperatureState | None

    @property
    def celsius(self) -> float | None:
        if self.temperature is None:
            return None
        if self.temperature.temperature_report is not None:
            return self.temperature.temperature_report.temperature
        if self.temperature.temperature_valid is False:
            return None
        return self.temperature.temperature


class Temperature(OwnedResource, TemperatureStateMixin):
    type: Literal[ResourceType.TEMPERATURE] = ResourceType.TEMPERATURE
    enabled: bool | None = None
    temperature: TemperatureState | None = None


class LightLevelReport(HueModel):
    changed: datetime | None = None
    light_level: int | None = None


class LightLevelState(HueModel):
    light_level: int | None = None
    light_level_valid: bool | None = None
    light_level_report: LightLevelReport | None = None

    @property
    def lux(self) -> float | None:
        if self.light_level_report is not None:
            value = self.light_level_report.light_level
        elif self.light_level_valid is not False:
            value = self.light_level
        else:
            value = None
        return 10 ** ((value - 1) / 10000) if value is not None else None


class LightLevelStateMixin:
    light: LightLevelState | None

    @property
    def lux(self) -> float | None:
        return self.light.lux if self.light else None


class LightLevel(OwnedResource, LightLevelStateMixin):
    type: Literal[ResourceType.LIGHT_LEVEL] = ResourceType.LIGHT_LEVEL
    enabled: bool | None = None
    light: LightLevelState | None = None


class GroupedLightLevel(OwnedResource):
    type: Literal[ResourceType.GROUPED_LIGHT_LEVEL] = ResourceType.GROUPED_LIGHT_LEVEL
    light: LightLevelState | None = None


class ControlMetadata(HueModel):
    control_id: int | None = None


class ButtonReport(HueModel):
    updated: datetime | None = None
    event: str | None = None


class ButtonState(HueModel):
    button_report: ButtonReport | None = None
    last_event: str | None = None
    repeat_interval: Milliseconds | None = Field(default=None, ge=0)
    event_values: list[str] | None = None


class Button(OwnedResource):
    type: Literal[ResourceType.BUTTON] = ResourceType.BUTTON
    metadata: ControlMetadata | None = None
    button: ButtonState | None = None


class ButtonConfiguration(HueRequest):
    repeat_interval: Milliseconds | None = Field(default=None, ge=0)


class ButtonUpdate(HueRequest):
    metadata: ControlMetadata | None = None
    button: ButtonConfiguration | None = None


class BellState(HueModel):
    bell_report: ButtonReport | None = None
    last_event: str | None = None


class BellButton(OwnedResource):
    type: Literal[ResourceType.BELL_BUTTON] = ResourceType.BELL_BUTTON
    metadata: ControlMetadata | None = None
    bell: BellState | None = None


class Rotation(HueModel):
    direction: str | None = None
    steps: int | None = None
    duration: Milliseconds | None = None


class RotaryReport(HueModel):
    updated: datetime | None = None
    action: str | None = None
    rotation: Rotation | None = None


class RelativeRotaryState(HueModel):
    rotary_report: RotaryReport | None = None
    last_event: RotaryReport | None = None


class RelativeRotary(OwnedResource):
    type: Literal[ResourceType.RELATIVE_ROTARY] = ResourceType.RELATIVE_ROTARY
    metadata: ControlMetadata | None = None
    relative_rotary: RelativeRotaryState | None = None


class ContactReport(HueModel):
    changed: datetime | None = None
    state: str | None = None


class Contact(OwnedResource):
    type: Literal[ResourceType.CONTACT] = ResourceType.CONTACT
    enabled: bool | None = None
    contact_report: ContactReport | None = None


class TamperReport(HueModel):
    changed: datetime | None = None
    source: str | None = None
    state: str | None = None


class Tamper(OwnedResource):
    type: Literal[ResourceType.TAMPER] = ResourceType.TAMPER
    tamper_reports: list[TamperReport] = Field(default_factory=list)


class SwitchInputConfiguration(OwnedResource):
    """New wall-switch configuration; switch_mode values depend on the bridge."""

    type: Literal[ResourceType.SWITCH_INPUT_CONFIGURATION] = (
        ResourceType.SWITCH_INPUT_CONFIGURATION
    )
    switch_mode: str | HueModel | None = None


class SwitchInputConfigurationUpdate(HueRequest):
    switch_mode: str | HueModel | None = None


class MotionSensorEvent(OwnedEvent, MotionStateMixin):
    enabled: bool | None = None
    motion: MotionState | None = None


class MotionEvent(MotionSensorEvent):
    type: Literal[ResourceType.MOTION] = ResourceType.MOTION
    sensitivity: MotionSensitivity | None = None


class CameraMotionEvent(MotionSensorEvent):
    type: Literal[ResourceType.CAMERA_MOTION] = ResourceType.CAMERA_MOTION


class TemperatureEvent(OwnedEvent, TemperatureStateMixin):
    type: Literal[ResourceType.TEMPERATURE] = ResourceType.TEMPERATURE
    enabled: bool | None = None
    temperature: TemperatureState | None = None


class LightLevelEvent(OwnedEvent, LightLevelStateMixin):
    type: Literal[ResourceType.LIGHT_LEVEL] = ResourceType.LIGHT_LEVEL
    enabled: bool | None = None
    light: LightLevelState | None = None


class ButtonEvent(OwnedEvent):
    type: Literal[ResourceType.BUTTON] = ResourceType.BUTTON
    metadata: ControlMetadata | None = None
    button: ButtonState | None = None


class BellButtonEvent(OwnedEvent):
    type: Literal[ResourceType.BELL_BUTTON] = ResourceType.BELL_BUTTON
    metadata: ControlMetadata | None = None
    bell: BellState | None = None


class RelativeRotaryEvent(OwnedEvent):
    type: Literal[ResourceType.RELATIVE_ROTARY] = ResourceType.RELATIVE_ROTARY
    metadata: ControlMetadata | None = None
    relative_rotary: RelativeRotaryState | None = None


class ContactEvent(OwnedEvent):
    type: Literal[ResourceType.CONTACT] = ResourceType.CONTACT
    enabled: bool | None = None
    contact_report: ContactReport | None = None


class TamperEvent(OwnedEvent):
    type: Literal[ResourceType.TAMPER] = ResourceType.TAMPER
    tamper_reports: list[TamperReport] | None = None


class GroupedMotionEvent(OwnedEvent, MotionStateMixin):
    type: Literal[ResourceType.GROUPED_MOTION] = ResourceType.GROUPED_MOTION
    motion: MotionState | None = None


class GroupedLightLevelEvent(OwnedEvent, LightLevelStateMixin):
    type: Literal[ResourceType.GROUPED_LIGHT_LEVEL] = ResourceType.GROUPED_LIGHT_LEVEL
    light: LightLevelState | None = None


class SwitchInputConfigurationEvent(OwnedEvent):
    type: Literal[ResourceType.SWITCH_INPUT_CONFIGURATION] = (
        ResourceType.SWITCH_INPUT_CONFIGURATION
    )
    switch_mode: str | HueModel | None = None
