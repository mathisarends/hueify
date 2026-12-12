"""The union of all snapshot models in a mixed resource listing."""

from typing import Annotated

from pydantic import Tag

from hueify.clip.models.automation import (
    BehaviorInstance,
    BehaviorScript,
    GeofenceClient,
    Geolocation,
)
from hueify.clip.models.base import FALLBACK_TAG, HueResource, resource_discriminator
from hueify.clip.models.connectivity import (
    Homekit,
    Matter,
    MatterFabric,
    WifiConnectivity,
    ZgpConnectivity,
    ZigbeeConnectivity,
    ZigbeeDeviceDiscovery,
)
from hueify.clip.models.devices import (
    Bridge,
    BridgeHome,
    Device,
    DevicePower,
    DeviceSoftwareUpdate,
    ServiceGroup,
    Speaker,
)
from hueify.clip.models.entertainment import Entertainment, EntertainmentConfiguration
from hueify.clip.models.groups import GroupedLight, Room, Zone
from hueify.clip.models.lights import Light
from hueify.clip.models.motion_areas import (
    ConvenienceAreaMotion,
    MotionAreaCandidate,
    MotionAreaConfiguration,
    SecurityAreaMotion,
)
from hueify.clip.models.scenes import Scene, SmartScene
from hueify.clip.models.sensors import (
    BellButton,
    Button,
    CameraMotion,
    Contact,
    GroupedLightLevel,
    GroupedMotion,
    LightLevel,
    Motion,
    RelativeRotary,
    SwitchInputConfiguration,
    Tamper,
    Temperature,
)

_ResourceVariants = (
    Annotated[Light, Tag("light")]
    | Annotated[GroupedLight, Tag("grouped_light")]
    | Annotated[Room, Tag("room")]
    | Annotated[Zone, Tag("zone")]
    | Annotated[Scene, Tag("scene")]
    | Annotated[SmartScene, Tag("smart_scene")]
    | Annotated[Device, Tag("device")]
    | Annotated[DevicePower, Tag("device_power")]
    | Annotated[DeviceSoftwareUpdate, Tag("device_software_update")]
    | Annotated[Bridge, Tag("bridge")]
    | Annotated[BridgeHome, Tag("bridge_home")]
    | Annotated[ServiceGroup, Tag("service_group")]
    | Annotated[Motion, Tag("motion")]
    | Annotated[CameraMotion, Tag("camera_motion")]
    | Annotated[Temperature, Tag("temperature")]
    | Annotated[LightLevel, Tag("light_level")]
    | Annotated[Button, Tag("button")]
    | Annotated[BellButton, Tag("bell_button")]
    | Annotated[RelativeRotary, Tag("relative_rotary")]
    | Annotated[Contact, Tag("contact")]
    | Annotated[Tamper, Tag("tamper")]
    | Annotated[GroupedMotion, Tag("grouped_motion")]
    | Annotated[GroupedLightLevel, Tag("grouped_light_level")]
    | Annotated[ZigbeeConnectivity, Tag("zigbee_connectivity")]
    | Annotated[ZgpConnectivity, Tag("zgp_connectivity")]
    | Annotated[WifiConnectivity, Tag("wifi_connectivity")]
    | Annotated[ZigbeeDeviceDiscovery, Tag("zigbee_device_discovery")]
    | Annotated[Entertainment, Tag("entertainment")]
    | Annotated[EntertainmentConfiguration, Tag("entertainment_configuration")]
    | Annotated[Speaker, Tag("speaker")]
    | Annotated[BehaviorScript, Tag("behavior_script")]
    | Annotated[BehaviorInstance, Tag("behavior_instance")]
    | Annotated[GeofenceClient, Tag("geofence_client")]
    | Annotated[Geolocation, Tag("geolocation")]
    | Annotated[Homekit, Tag("homekit")]
    | Annotated[Matter, Tag("matter")]
    | Annotated[MatterFabric, Tag("matter_fabric")]
    | Annotated[ConvenienceAreaMotion, Tag("convenience_area_motion")]
    | Annotated[SecurityAreaMotion, Tag("security_area_motion")]
    | Annotated[MotionAreaCandidate, Tag("motion_area_candidate")]
    | Annotated[MotionAreaConfiguration, Tag("motion_area_configuration")]
    | Annotated[SwitchInputConfiguration, Tag("switch_input_configuration")]
    | Annotated[HueResource, Tag(FALLBACK_TAG)]
)


AnyHueResource = Annotated[_ResourceVariants, resource_discriminator(_ResourceVariants)]
