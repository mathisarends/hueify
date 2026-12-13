"""The bridge's CLIP v2 API: typed endpoints, raw JSON and the event stream.

The request and response models live in ``hueify.clip.models``.
"""

from hueify.clip.client import ClipClient
from hueify.clip.endpoints import (
    DeletableEndpoint,
    Endpoint,
    ManagedEndpoint,
    ResourceId,
    WritableEndpoint,
)
from hueify.clip.events import (
    ConnectionStatus,
    EventHandler,
    EventStream,
    ReconnectPolicy,
    RetryEvent,
    Watch,
)
from hueify.clip.http import RawClient
from hueify.clip.inventory import Inventory
from hueify.clip.models import (
    ButtonEvent,
    ColorXY,
    DeviceEvent,
    EntertainmentConfigurationEvent,
    GroupEvent,
    HueEvent,
    LightEvent,
    LightLevelEvent,
    MotionEvent,
    RoomEvent,
    SceneEvent,
    SmartSceneEvent,
    TemperatureEvent,
    ZoneEvent,
)

__all__ = [
    "ButtonEvent",
    "ClipClient",
    "ColorXY",
    "ConnectionStatus",
    "DeletableEndpoint",
    "DeviceEvent",
    "Endpoint",
    "EntertainmentConfigurationEvent",
    "EventHandler",
    "EventStream",
    "GroupEvent",
    "HueEvent",
    "Inventory",
    "LightEvent",
    "LightLevelEvent",
    "ManagedEndpoint",
    "MotionEvent",
    "RawClient",
    "ReconnectPolicy",
    "ResourceId",
    "RetryEvent",
    "RoomEvent",
    "SceneEvent",
    "SmartSceneEvent",
    "TemperatureEvent",
    "Watch",
    "WritableEndpoint",
    "ZoneEvent",
]
