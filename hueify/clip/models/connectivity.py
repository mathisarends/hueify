"""Radio links and the HomeKit and Matter integrations."""

from datetime import datetime
from typing import Literal

from hueify.clip.models.base import (
    HueModel,
    HueRequest,
    OwnedEvent,
    OwnedResource,
    ResourceType,
)

type ZigbeeChannelValue = Literal[
    "channel_11", "channel_15", "channel_20", "channel_25"
]


class ZigbeeChannel(HueModel):
    value: ZigbeeChannelValue | None = None
    status: str | None = None


class ZigbeeConnectivity(OwnedResource):
    type: Literal[ResourceType.ZIGBEE_CONNECTIVITY] = ResourceType.ZIGBEE_CONNECTIVITY
    status: str | None = None
    mac_address: str | None = None
    channel: ZigbeeChannel | None = None
    extended_pan_id: str | None = None


class ZigbeeConnectivityUpdate(HueRequest):
    channel: ZigbeeChannel | None = None


class ZgpConnectivity(OwnedResource):
    type: Literal[ResourceType.ZGP_CONNECTIVITY] = ResourceType.ZGP_CONNECTIVITY
    status: str | None = None
    source_id: str | None = None


class WifiSignalStrength(HueModel):
    status: str | None = None
    value: int | None = None


class WifiConnectivity(OwnedResource):
    type: Literal[ResourceType.WIFI_CONNECTIVITY] = ResourceType.WIFI_CONNECTIVITY
    status: str | None = None
    mac_address: str | None = None
    signal_strength: WifiSignalStrength | None = None


class DiscoveryAction(HueRequest):
    action_type: Literal["search"] = "search"


class ZigbeeDeviceDiscovery(OwnedResource):
    type: Literal[ResourceType.ZIGBEE_DEVICE_DISCOVERY] = (
        ResourceType.ZIGBEE_DEVICE_DISCOVERY
    )
    status: str | None = None


class ZigbeeDeviceDiscoveryUpdate(HueRequest):
    action: DiscoveryAction | None = None


class Homekit(OwnedResource):
    type: Literal[ResourceType.HOMEKIT] = ResourceType.HOMEKIT
    status: str | None = None
    action: str | None = None


class HomekitUpdate(HueRequest):
    action: Literal["homekit_reset"] | None = None


class Matter(OwnedResource):
    type: Literal[ResourceType.MATTER] = ResourceType.MATTER
    has_qr_code: bool | None = None
    max_fabrics: int | None = None


class MatterAction(HueRequest):
    action_type: Literal["matter_reset"] = "matter_reset"


class MatterUpdate(HueRequest):
    action: MatterAction | None = None


class MatterFabricData(HueModel):
    label: str | None = None
    vendor_id: int | None = None


class MatterFabric(OwnedResource):
    type: Literal[ResourceType.MATTER_FABRIC] = ResourceType.MATTER_FABRIC
    status: str | None = None
    fabric_data: MatterFabricData | None = None
    creation_time: datetime | None = None


class ZigbeeConnectivityEvent(OwnedEvent):
    type: Literal[ResourceType.ZIGBEE_CONNECTIVITY] = ResourceType.ZIGBEE_CONNECTIVITY
    status: str | None = None
    mac_address: str | None = None
    channel: ZigbeeChannel | None = None
    extended_pan_id: str | None = None


class ZgpConnectivityEvent(OwnedEvent):
    type: Literal[ResourceType.ZGP_CONNECTIVITY] = ResourceType.ZGP_CONNECTIVITY
    status: str | None = None
    source_id: str | None = None


class WifiConnectivityEvent(OwnedEvent):
    type: Literal[ResourceType.WIFI_CONNECTIVITY] = ResourceType.WIFI_CONNECTIVITY
    status: str | None = None
    mac_address: str | None = None
    signal_strength: WifiSignalStrength | None = None


class ZigbeeDeviceDiscoveryEvent(OwnedEvent):
    type: Literal[ResourceType.ZIGBEE_DEVICE_DISCOVERY] = (
        ResourceType.ZIGBEE_DEVICE_DISCOVERY
    )
    status: str | None = None


class HomekitEvent(OwnedEvent):
    type: Literal[ResourceType.HOMEKIT] = ResourceType.HOMEKIT
    status: str | None = None
    action: str | None = None


class MatterEvent(OwnedEvent):
    type: Literal[ResourceType.MATTER] = ResourceType.MATTER
    has_qr_code: bool | None = None
    max_fabrics: int | None = None


class MatterFabricEvent(OwnedEvent):
    type: Literal[ResourceType.MATTER_FABRIC] = ResourceType.MATTER_FABRIC
    status: str | None = None
    fabric_data: MatterFabricData | None = None
    creation_time: datetime | None = None
