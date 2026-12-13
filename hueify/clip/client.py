"""The catalog of every CLIP v2 resource."""

import ssl
from contextlib import AsyncExitStack
from types import TracebackType
from typing import Protocol, Self
from weakref import WeakSet

import httpx2

from hueify.clip import models as m
from hueify.clip.endpoints import (
    DeletableEndpoint,
    Endpoint,
    ManagedEndpoint,
    WritableEndpoint,
)
from hueify.clip.events import DEFAULT_EVENT_QUEUE_SIZE, EventStream, ReconnectPolicy
from hueify.clip.http import HttpClient, RawClient
from hueify.clip.inventory import Inventory
from hueify.credentials import HueBridgeCredentials


class _Session(Protocol):
    async def close(self) -> None:
        """Release what the session holds on the bridge. Repeating it is harmless."""


class ClipClient:
    """One bridge session: typed endpoints, raw JSON and the event stream.

    ``Hue`` builds on this client and exposes it as ``hue.clip``. Use it for
    resources and fields that the handles do not cover.
    """

    def __init__(
        self,
        credentials: HueBridgeCredentials,
        *,
        reconnect: ReconnectPolicy | None = None,
        event_queue_size: int = DEFAULT_EVENT_QUEUE_SIZE,
        timeout: float | httpx2.Timeout | None = 10.0,
        verify_ssl: bool | ssl.SSLContext = False,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        http = HttpClient(
            credentials, timeout=timeout, verify_ssl=verify_ssl, transport=transport
        )
        self._http = http
        self._sessions: WeakSet[_Session] = WeakSet()
        self._closed = False
        self.credentials = credentials
        self.events = EventStream(
            credentials,
            reconnect,
            queue_size=event_queue_size,
            verify_ssl=verify_ssl,
            transport=transport,
        )
        self.raw = RawClient(http)
        self.resources = Inventory(http)

        # Lights, groups and scenes
        self.lights = WritableEndpoint(http, "light", m.Light, update=m.LightUpdate)
        self.grouped_lights = WritableEndpoint(
            http, "grouped_light", m.GroupedLight, update=m.LightUpdate
        )
        self.rooms = ManagedEndpoint(
            http, "room", m.Room, update=m.GroupUpdate, create=m.GroupCreate
        )
        self.zones = ManagedEndpoint(
            http, "zone", m.Zone, update=m.GroupUpdate, create=m.GroupCreate
        )
        self.scenes = ManagedEndpoint(
            http, "scene", m.Scene, update=m.SceneUpdate, create=m.SceneCreate
        )
        self.smart_scenes = ManagedEndpoint(
            http,
            "smart_scene",
            m.SmartScene,
            update=m.SmartSceneUpdate,
            create=m.SmartSceneCreate,
        )

        # Entertainment
        self.entertainment = WritableEndpoint(
            http,
            "entertainment_configuration",
            m.EntertainmentConfiguration,
            update=m.EntertainmentConfigurationUpdate,
        )
        self.entertainment_services = WritableEndpoint(
            http, "entertainment", m.Entertainment, update=m.ResourceUpdate
        )

        # Devices and the bridge itself
        self.devices = DeletableEndpoint(
            http, "device", m.Device, update=m.DeviceUpdate
        )
        self.device_power = Endpoint(http, "device_power", m.DevicePower)
        self.device_software_updates = WritableEndpoint(
            http,
            "device_software_update",
            m.DeviceSoftwareUpdate,
            update=m.DeviceSoftwareUpdateUpdate,
        )
        self.speakers = WritableEndpoint(
            http, "speaker", m.Speaker, update=m.ResourceUpdate
        )
        self.bridges = WritableEndpoint(
            http, "bridge", m.Bridge, update=m.ResourceUpdate
        )
        self.bridge_homes = Endpoint(http, "bridge_home", m.BridgeHome)
        self.service_groups = WritableEndpoint(
            http, "service_group", m.ServiceGroup, update=m.ServiceGroupUpdate
        )

        # Sensors and buttons
        self.motions = WritableEndpoint(http, "motion", m.Motion, update=m.MotionUpdate)
        self.camera_motions = WritableEndpoint(
            http, "camera_motion", m.CameraMotion, update=m.EnabledUpdate
        )
        self.grouped_motions = WritableEndpoint(
            http, "grouped_motion", m.GroupedMotion, update=m.ResourceUpdate
        )
        self.temperatures = WritableEndpoint(
            http, "temperature", m.Temperature, update=m.EnabledUpdate
        )
        self.light_levels = WritableEndpoint(
            http, "light_level", m.LightLevel, update=m.EnabledUpdate
        )
        self.grouped_light_levels = WritableEndpoint(
            http, "grouped_light_level", m.GroupedLightLevel, update=m.ResourceUpdate
        )
        self.buttons = WritableEndpoint(http, "button", m.Button, update=m.ButtonUpdate)
        self.bell_buttons = WritableEndpoint(
            http, "bell_button", m.BellButton, update=m.ResourceUpdate
        )
        self.relative_rotaries = WritableEndpoint(
            http, "relative_rotary", m.RelativeRotary, update=m.ResourceUpdate
        )
        self.contacts = WritableEndpoint(
            http, "contact", m.Contact, update=m.EnabledUpdate
        )
        self.tampers = WritableEndpoint(
            http, "tamper", m.Tamper, update=m.ResourceUpdate
        )
        self.switch_input_configurations = WritableEndpoint(
            http,
            "switch_input_configuration",
            m.SwitchInputConfiguration,
            update=m.SwitchInputConfigurationUpdate,
        )

        # Motion areas
        self.convenience_area_motions = WritableEndpoint(
            http,
            "convenience_area_motion",
            m.ConvenienceAreaMotion,
            update=m.EnabledUpdate,
        )
        self.security_area_motions = WritableEndpoint(
            http, "security_area_motion", m.SecurityAreaMotion, update=m.EnabledUpdate
        )
        self.motion_area_candidates = WritableEndpoint(
            http,
            "motion_area_candidate",
            m.MotionAreaCandidate,
            update=m.ResourceUpdate,
        )
        self.motion_area_configurations = WritableEndpoint(
            http,
            "motion_area_configuration",
            m.MotionAreaConfiguration,
            update=m.EnabledUpdate,
        )

        # Connectivity
        self.zigbee_connectivity = WritableEndpoint(
            http,
            "zigbee_connectivity",
            m.ZigbeeConnectivity,
            update=m.ZigbeeConnectivityUpdate,
        )
        self.zigbee_device_discovery = WritableEndpoint(
            http,
            "zigbee_device_discovery",
            m.ZigbeeDeviceDiscovery,
            update=m.ZigbeeDeviceDiscoveryUpdate,
        )
        self.zgp_connectivity = WritableEndpoint(
            http, "zgp_connectivity", m.ZgpConnectivity, update=m.ResourceUpdate
        )
        self.wifi_connectivity = WritableEndpoint(
            http, "wifi_connectivity", m.WifiConnectivity, update=m.ResourceUpdate
        )
        self.homekit = WritableEndpoint(
            http, "homekit", m.Homekit, update=m.HomekitUpdate
        )
        self.matter = WritableEndpoint(http, "matter", m.Matter, update=m.MatterUpdate)
        self.matter_fabrics = WritableEndpoint(
            http, "matter_fabric", m.MatterFabric, update=m.ResourceUpdate
        )

        # Automation
        self.behavior_scripts = WritableEndpoint(
            http, "behavior_script", m.BehaviorScript, update=m.ResourceUpdate
        )
        self.behavior_instances = WritableEndpoint(
            http,
            "behavior_instance",
            m.BehaviorInstance,
            update=m.BehaviorInstanceUpdate,
        )
        self.geofence_clients = WritableEndpoint(
            http, "geofence_client", m.GeofenceClient, update=m.GeofenceClientUpdate
        )
        self.geolocations = WritableEndpoint(
            http, "geolocation", m.Geolocation, update=m.ResourceUpdate
        )

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.close()

    def adopt(self, session: _Session) -> None:
        """Close the session together with this client, while it can still send."""
        if self._closed:
            raise RuntimeError("Cannot open a session after the client has closed")
        self._sessions.add(session)

    async def application_id(self) -> str | None:
        """Ask the bridge for the ID it uses in fields such as ``active_streamer``."""
        return await self._http.application_id()

    async def close(self) -> None:
        """Close sessions, events and HTTP, even if one of them fails."""
        self._closed = True
        sessions = tuple(self._sessions)
        self._sessions.clear()
        async with AsyncExitStack() as cleanup:
            cleanup.push_async_callback(self._http.close)
            cleanup.push_async_callback(self.events.close)
            for session in sessions:
                cleanup.push_async_callback(session.close)
