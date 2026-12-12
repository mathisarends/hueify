"""Areas that combine several motion sensors."""

from typing import Literal

from pydantic import Field

from hueify.clip.models.base import (
    OwnedEvent,
    OwnedResource,
    ResourceReference,
    ResourceType,
)
from hueify.clip.models.sensors import MotionSensorEvent, MotionState


class ConvenienceAreaMotion(OwnedResource):
    type: Literal[ResourceType.CONVENIENCE_AREA_MOTION] = (
        ResourceType.CONVENIENCE_AREA_MOTION
    )
    enabled: bool | None = None
    motion: MotionState | None = None


class SecurityAreaMotion(OwnedResource):
    type: Literal[ResourceType.SECURITY_AREA_MOTION] = ResourceType.SECURITY_AREA_MOTION
    enabled: bool | None = None
    motion: MotionState | None = None


class MotionAreaCandidate(OwnedResource):
    type: Literal[ResourceType.MOTION_AREA_CANDIDATE] = (
        ResourceType.MOTION_AREA_CANDIDATE
    )
    motion_sensors: list[ResourceReference] = Field(default_factory=list)


class MotionAreaConfiguration(OwnedResource):
    type: Literal[ResourceType.MOTION_AREA_CONFIGURATION] = (
        ResourceType.MOTION_AREA_CONFIGURATION
    )
    enabled: bool | None = None
    motion_sensors: list[ResourceReference] = Field(default_factory=list)


class ConvenienceAreaMotionEvent(MotionSensorEvent):
    type: Literal[ResourceType.CONVENIENCE_AREA_MOTION] = (
        ResourceType.CONVENIENCE_AREA_MOTION
    )


class SecurityAreaMotionEvent(MotionSensorEvent):
    type: Literal[ResourceType.SECURITY_AREA_MOTION] = ResourceType.SECURITY_AREA_MOTION


class MotionAreaCandidateEvent(OwnedEvent):
    type: Literal[ResourceType.MOTION_AREA_CANDIDATE] = (
        ResourceType.MOTION_AREA_CANDIDATE
    )
    motion_sensors: list[ResourceReference] | None = None


class MotionAreaConfigurationEvent(OwnedEvent):
    type: Literal[ResourceType.MOTION_AREA_CONFIGURATION] = (
        ResourceType.MOTION_AREA_CONFIGURATION
    )
    enabled: bool | None = None
    motion_sensors: list[ResourceReference] | None = None
