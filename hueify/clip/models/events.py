"""The union of all event models and the container the bridge sends."""

from datetime import datetime
from typing import Annotated

from pydantic import Field, Tag

from hueify.clip.models.automation import (
    BehaviorInstanceEvent,
    BehaviorScriptEvent,
    GeofenceClientEvent,
    GeolocationEvent,
)
from hueify.clip.models.base import (
    FALLBACK_TAG,
    HueEvent,
    HueModel,
    resource_discriminator,
)
from hueify.clip.models.connectivity import (
    HomekitEvent,
    MatterEvent,
    MatterFabricEvent,
    WifiConnectivityEvent,
    ZgpConnectivityEvent,
    ZigbeeConnectivityEvent,
    ZigbeeDeviceDiscoveryEvent,
)
from hueify.clip.models.devices import (
    BridgeEvent,
    BridgeHomeEvent,
    DeviceEvent,
    DevicePowerEvent,
    DeviceSoftwareUpdateEvent,
    ServiceGroupEvent,
    SpeakerEvent,
)
from hueify.clip.models.entertainment import (
    EntertainmentConfigurationEvent,
    EntertainmentEvent,
)
from hueify.clip.models.groups import GroupedLightEvent, RoomEvent, ZoneEvent
from hueify.clip.models.lights import LightEvent
from hueify.clip.models.motion_areas import (
    ConvenienceAreaMotionEvent,
    MotionAreaCandidateEvent,
    MotionAreaConfigurationEvent,
    SecurityAreaMotionEvent,
)
from hueify.clip.models.scenes import SceneEvent, SmartSceneEvent
from hueify.clip.models.sensors import (
    BellButtonEvent,
    ButtonEvent,
    CameraMotionEvent,
    ContactEvent,
    GroupedLightLevelEvent,
    GroupedMotionEvent,
    LightLevelEvent,
    MotionEvent,
    RelativeRotaryEvent,
    SwitchInputConfigurationEvent,
    TamperEvent,
    TemperatureEvent,
)

_EventVariants = (
    Annotated[LightEvent, Tag("light")]
    | Annotated[RoomEvent, Tag("room")]
    | Annotated[ZoneEvent, Tag("zone")]
    | Annotated[SceneEvent, Tag("scene")]
    | Annotated[EntertainmentConfigurationEvent, Tag("entertainment_configuration")]
    | Annotated[DeviceEvent, Tag("device")]
    | Annotated[DevicePowerEvent, Tag("device_power")]
    | Annotated[DeviceSoftwareUpdateEvent, Tag("device_software_update")]
    | Annotated[BridgeEvent, Tag("bridge")]
    | Annotated[BridgeHomeEvent, Tag("bridge_home")]
    | Annotated[ServiceGroupEvent, Tag("service_group")]
    | Annotated[MotionEvent, Tag("motion")]
    | Annotated[CameraMotionEvent, Tag("camera_motion")]
    | Annotated[TemperatureEvent, Tag("temperature")]
    | Annotated[LightLevelEvent, Tag("light_level")]
    | Annotated[ButtonEvent, Tag("button")]
    | Annotated[BellButtonEvent, Tag("bell_button")]
    | Annotated[RelativeRotaryEvent, Tag("relative_rotary")]
    | Annotated[ContactEvent, Tag("contact")]
    | Annotated[TamperEvent, Tag("tamper")]
    | Annotated[GroupedMotionEvent, Tag("grouped_motion")]
    | Annotated[GroupedLightLevelEvent, Tag("grouped_light_level")]
    | Annotated[ZigbeeConnectivityEvent, Tag("zigbee_connectivity")]
    | Annotated[ZgpConnectivityEvent, Tag("zgp_connectivity")]
    | Annotated[WifiConnectivityEvent, Tag("wifi_connectivity")]
    | Annotated[ZigbeeDeviceDiscoveryEvent, Tag("zigbee_device_discovery")]
    | Annotated[EntertainmentEvent, Tag("entertainment")]
    | Annotated[SpeakerEvent, Tag("speaker")]
    | Annotated[BehaviorScriptEvent, Tag("behavior_script")]
    | Annotated[BehaviorInstanceEvent, Tag("behavior_instance")]
    | Annotated[GeofenceClientEvent, Tag("geofence_client")]
    | Annotated[GeolocationEvent, Tag("geolocation")]
    | Annotated[HomekitEvent, Tag("homekit")]
    | Annotated[MatterEvent, Tag("matter")]
    | Annotated[MatterFabricEvent, Tag("matter_fabric")]
    | Annotated[ConvenienceAreaMotionEvent, Tag("convenience_area_motion")]
    | Annotated[SecurityAreaMotionEvent, Tag("security_area_motion")]
    | Annotated[MotionAreaCandidateEvent, Tag("motion_area_candidate")]
    | Annotated[MotionAreaConfigurationEvent, Tag("motion_area_configuration")]
    | Annotated[SwitchInputConfigurationEvent, Tag("switch_input_configuration")]
    | Annotated[SmartSceneEvent, Tag("smart_scene")]
    | Annotated[GroupedLightEvent, Tag("grouped_light")]
    | Annotated[HueEvent, Tag(FALLBACK_TAG)]
)


AnyHueEvent = Annotated[_EventVariants, resource_discriminator(_EventVariants)]


class HueEventMessage(HueModel):
    """One container of an event stream payload, holding the changed resources."""

    data: list[AnyHueEvent] = Field(default_factory=list)
    type: str | None = None
    creationtime: datetime | None = None
