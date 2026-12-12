"""Devices, bridges and the services every device offers."""

from typing import Literal

from pydantic import Field

from hueify.clip.models.base import (
    HueEvent,
    HueModel,
    HueRequest,
    HueResource,
    IdentifyAction,
    MetadataUpdate,
    NamedServiceMixin,
    OwnedEvent,
    OwnedResource,
    ResourceReference,
    ResourceType,
)


class UserTest(HueModel):
    usertest: bool | None = None
    status: str | None = None


class UserTestUpdate(HueRequest):
    usertest: bool


class ProductData(HueModel):
    model_id: str | None = None
    manufacturer_name: str | None = None
    product_name: str | None = None
    product_archetype: str | None = None
    certified: bool | None = None
    software_version: str | None = None
    hardware_platform_type: str | None = None


class Device(OwnedResource, NamedServiceMixin):
    type: Literal[ResourceType.DEVICE] = ResourceType.DEVICE
    metadata: MetadataUpdate | None = None
    product_data: ProductData | None = None
    services: list[ResourceReference] = Field(default_factory=list)
    identify: HueModel | None = None
    usertest: UserTest | None = None


class DeviceUpdate(HueRequest):
    metadata: MetadataUpdate | None = None
    identify: IdentifyAction | None = None
    usertest: UserTestUpdate | None = None


class PowerState(HueModel):
    battery_state: str | None = None
    battery_level: int | None = Field(default=None, ge=0, le=100)


class DevicePower(OwnedResource):
    type: Literal[ResourceType.DEVICE_POWER] = ResourceType.DEVICE_POWER
    power_state: PowerState | None = None


class SoftwareInstall(HueRequest):
    install_state: Literal["install"] = "install"


class DeviceSoftwareUpdate(OwnedResource):
    type: Literal[ResourceType.DEVICE_SOFTWARE_UPDATE] = (
        ResourceType.DEVICE_SOFTWARE_UPDATE
    )
    state: str | None = None
    problems: list[str] = Field(default_factory=list)


class DeviceSoftwareUpdateUpdate(HueRequest):
    install: SoftwareInstall | None = None


class TimeZone(HueModel):
    time_zone: str


class Bridge(OwnedResource):
    type: Literal[ResourceType.BRIDGE] = ResourceType.BRIDGE
    bridge_id: str | None = None
    time_zone: TimeZone | None = None


class BridgeHome(HueResource):
    type: Literal[ResourceType.BRIDGE_HOME] = ResourceType.BRIDGE_HOME
    children: list[ResourceReference] = Field(default_factory=list)
    services: list[ResourceReference] = Field(default_factory=list)


class ServiceGroup(HueResource):
    type: Literal[ResourceType.SERVICE_GROUP] = ResourceType.SERVICE_GROUP
    services: list[ResourceReference] = Field(default_factory=list)


class ServiceGroupUpdate(HueRequest):
    services: list[ResourceReference] | None = None


class Speaker(OwnedResource):
    type: Literal[ResourceType.SPEAKER] = ResourceType.SPEAKER
    alerts: list[str] = Field(default_factory=list)


class DeviceEvent(OwnedEvent, NamedServiceMixin):
    type: Literal[ResourceType.DEVICE] = ResourceType.DEVICE
    metadata: MetadataUpdate | None = None
    product_data: ProductData | None = None
    services: list[ResourceReference] | None = None
    identify: HueModel | None = None
    usertest: UserTest | None = None


class DevicePowerEvent(OwnedEvent):
    type: Literal[ResourceType.DEVICE_POWER] = ResourceType.DEVICE_POWER
    power_state: PowerState | None = None


class DeviceSoftwareUpdateEvent(OwnedEvent):
    type: Literal[ResourceType.DEVICE_SOFTWARE_UPDATE] = (
        ResourceType.DEVICE_SOFTWARE_UPDATE
    )
    state: str | None = None
    problems: list[str] | None = None


class BridgeEvent(OwnedEvent):
    type: Literal[ResourceType.BRIDGE] = ResourceType.BRIDGE
    bridge_id: str | None = None
    time_zone: TimeZone | None = None


class BridgeHomeEvent(HueEvent):
    type: Literal[ResourceType.BRIDGE_HOME] = ResourceType.BRIDGE_HOME
    children: list[ResourceReference] | None = None
    services: list[ResourceReference] | None = None


class ServiceGroupEvent(HueEvent):
    type: Literal[ResourceType.SERVICE_GROUP] = ResourceType.SERVICE_GROUP
    services: list[ResourceReference] | None = None


class SpeakerEvent(OwnedEvent):
    type: Literal[ResourceType.SPEAKER] = ResourceType.SPEAKER
    alerts: list[str] | None = None
