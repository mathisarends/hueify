import ssl
from collections.abc import Callable
from types import TracebackType
from typing import Self, cast, overload

import httpx2

from hueify.clip import HttpClient, RawClient
from hueify.clip import models as m
from hueify.clip.events import (
    DEFAULT_EVENT_QUEUE_SIZE,
    ConnectionHandler,
    EventHandler,
    EventResourceType,
    EventStream,
    ReconnectPolicy,
    RetryHandler,
    RetrySubscriptions,
    StreamEvent,
)
from hueify.clip.models import HueEvent
from hueify.credentials import load_credentials
from hueify.entertainment import EntertainmentNamespace
from hueify.resources import (
    BehaviorInstanceNamespace,
    DeviceNamespace,
    DeviceSoftwareUpdateNamespace,
    GeofenceClientNamespace,
    GroupedLightNamespace,
    GroupServices,
    HomekitNamespace,
    LightNamespace,
    MatterNamespace,
    MotionNamespace,
    ResourceRegistry,
    RoomNamespace,
    SceneNamespace,
    SmartSceneNamespace,
    ZigbeeDeviceDiscoveryNamespace,
    ZoneNamespace,
)


class Hueify:
    """Typed, stateless client for the Philips Hue CLIP v2 API.

    Credentials are read from the constructor arguments, the
    ``HUE_BRIDGE_IP``/``HUE_APP_KEY`` environment variables and a ``.env``
    file, in that order. ``HUE_CLIENT_KEY`` comes along for entertainment
    streaming, which is the only thing that needs it.

    Subscribing to events and starting the stream read better on the client
    itself, so those delegate to ``hue.events``, which owns the connection and
    reports its state. ``verify_ssl`` controls TLS certificate verification for
    both REST requests and the event stream.
    """

    def __init__(
        self,
        bridge_ip: str | None = None,
        app_key: str | None = None,
        client_key: str | None = None,
        reconnect: ReconnectPolicy | None = None,
        *,
        event_queue_size: int = DEFAULT_EVENT_QUEUE_SIZE,
        timeout: float | httpx2.Timeout | None = 10.0,
        verify_ssl: bool | ssl.SSLContext = False,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        self._credentials = load_credentials(bridge_ip, app_key, client_key)
        self._retries = RetrySubscriptions()
        self.events = EventStream(
            self._credentials,
            reconnect,
            queue_size=event_queue_size,
            verify_ssl=verify_ssl,
            emit_retry=self._retries.emit,
        )
        self._http_client = HttpClient(
            self._credentials,
            timeout=timeout,
            verify_ssl=verify_ssl,
            transport=transport,
        )
        self.raw = RawClient(self._http_client)
        self.resources = ResourceRegistry(self._http_client)
        registry = self.resources
        self.lights = registry.register(LightNamespace(self._http_client))
        self.grouped_lights = registry.register(
            GroupedLightNamespace(self._http_client)
        )
        self.scenes = registry.register(SceneNamespace(self._http_client))
        services = GroupServices(self.lights, self.scenes, self.grouped_lights)
        self.rooms = registry.register(
            RoomNamespace(self._http_client, services=services)
        )
        self.zones = registry.register(
            ZoneNamespace(self._http_client, services=services)
        )
        self.entertainment = registry.register(
            EntertainmentNamespace(
                self._http_client, self._credentials, emit_retry=self._retries.emit
            )
        )
        self.smart_scenes = registry.register(SmartSceneNamespace(self._http_client))
        self.devices = registry.register(DeviceNamespace(self._http_client))
        self.device_power = registry.read_only(
            "device_power", m.HueApiResponse[m.DevicePower]
        )
        self.device_software_updates = registry.register(
            DeviceSoftwareUpdateNamespace(self._http_client)
        )
        self.bridges = registry.writable("bridge", m.Bridge, m.ResourceUpdate)
        self.bridge_homes = registry.read_only(
            "bridge_home", m.HueApiResponse[m.BridgeHome]
        )
        self.service_groups = registry.writable(
            "service_group", m.ServiceGroup, m.ServiceGroupUpdate
        )
        self.motions = registry.register(MotionNamespace(self._http_client))
        self.camera_motions = registry.enabled("camera_motion", m.CameraMotion)
        self.temperatures = registry.enabled("temperature", m.Temperature)
        self.light_levels = registry.enabled("light_level", m.LightLevel)
        self.buttons = registry.writable("button", m.Button, m.ButtonUpdate)
        self.bell_buttons = registry.writable(
            "bell_button", m.BellButton, m.ResourceUpdate
        )
        self.relative_rotaries = registry.writable(
            "relative_rotary", m.RelativeRotary, m.ResourceUpdate
        )
        self.contacts = registry.enabled("contact", m.Contact)
        self.tampers = registry.writable("tamper", m.Tamper, m.ResourceUpdate)
        self.grouped_motions = registry.writable(
            "grouped_motion", m.GroupedMotion, m.ResourceUpdate
        )
        self.grouped_light_levels = registry.writable(
            "grouped_light_level", m.GroupedLightLevel, m.ResourceUpdate
        )
        self.zigbee_connectivity = registry.writable(
            "zigbee_connectivity", m.ZigbeeConnectivity, m.ZigbeeConnectivityUpdate
        )
        self.zgp_connectivity = registry.writable(
            "zgp_connectivity", m.ZgpConnectivity, m.ResourceUpdate
        )
        self.wifi_connectivity = registry.writable(
            "wifi_connectivity", m.WifiConnectivity, m.ResourceUpdate
        )
        self.zigbee_device_discovery = registry.register(
            ZigbeeDeviceDiscoveryNamespace(self._http_client)
        )
        self.entertainment_services = registry.writable(
            "entertainment", m.Entertainment, m.ResourceUpdate
        )
        self.speakers = registry.writable("speaker", m.Speaker, m.ResourceUpdate)
        self.behavior_scripts = registry.writable(
            "behavior_script", m.BehaviorScript, m.ResourceUpdate
        )
        self.behavior_instances = registry.register(
            BehaviorInstanceNamespace(self._http_client)
        )
        self.geofence_clients = registry.register(
            GeofenceClientNamespace(self._http_client)
        )
        self.geolocations = registry.writable(
            "geolocation", m.Geolocation, m.ResourceUpdate
        )
        self.homekit = registry.register(HomekitNamespace(self._http_client))
        self.matter = registry.register(MatterNamespace(self._http_client))
        self.matter_fabrics = registry.writable(
            "matter_fabric", m.MatterFabric, m.ResourceUpdate
        )
        self.convenience_area_motions = registry.enabled(
            "convenience_area_motion", m.ConvenienceAreaMotion
        )
        self.security_area_motions = registry.enabled(
            "security_area_motion", m.SecurityAreaMotion
        )
        self.motion_area_candidates = registry.writable(
            "motion_area_candidate", m.MotionAreaCandidate, m.ResourceUpdate
        )
        self.motion_area_configurations = registry.enabled(
            "motion_area_configuration", m.MotionAreaConfiguration
        )
        self.switch_input_configurations = registry.writable(
            "switch_input_configuration",
            m.SwitchInputConfiguration,
            m.SwitchInputConfigurationUpdate,
        )

    async def __aenter__(self) -> Self:
        return self

    @overload
    def on(self, resource_type: StreamEvent, handler: RetryHandler) -> RetryHandler: ...

    @overload
    def on(
        self, resource_type: StreamEvent, handler: None = None
    ) -> Callable[[RetryHandler], RetryHandler]: ...

    @overload
    def on[T: HueEvent](
        self, resource_type: EventResourceType, handler: EventHandler[T]
    ) -> EventHandler[T]: ...

    @overload
    def on[T: HueEvent](
        self, resource_type: EventResourceType, handler: None = None
    ) -> Callable[[EventHandler[T]], EventHandler[T]]: ...

    def on[T: HueEvent](
        self,
        resource_type: EventResourceType | StreamEvent,
        handler: EventHandler[T] | RetryHandler | None = None,
    ) -> (
        EventHandler[T]
        | RetryHandler
        | Callable[[EventHandler[T]], EventHandler[T]]
        | Callable[[RetryHandler], RetryHandler]
    ):
        if resource_type is StreamEvent.RETRY:
            if handler is None:
                return self._retries.subscribe
            return self._retries.subscribe(cast(RetryHandler, handler))
        return self.events.on(resource_type, cast(EventHandler[T] | None, handler))

    @overload
    def off(self, resource_type: StreamEvent, handler: RetryHandler) -> None: ...

    @overload
    def off[T: HueEvent](
        self, resource_type: EventResourceType, handler: EventHandler[T]
    ) -> None: ...

    def off[T: HueEvent](
        self,
        resource_type: EventResourceType | StreamEvent,
        handler: EventHandler[T] | RetryHandler,
    ) -> None:
        if resource_type is StreamEvent.RETRY:
            self._retries.unsubscribe(cast(RetryHandler, handler))
        else:
            self.events.off(resource_type, cast(EventHandler[T], handler))

    def on_connection_change(self, handler: ConnectionHandler) -> ConnectionHandler:
        return self.events.on_connection_change(handler)

    def off_connection_change(self, handler: ConnectionHandler) -> None:
        self.events.off_connection_change(handler)

    async def start_stream(self, timeout_seconds: float | None = None) -> None:
        """Start receiving events in the background; calling twice is harmless.

        Pass a timeout to wait for the first connection. Authentication
        failures are raised immediately. Retryable failures keep the stream
        reconnecting in the background, even after a timeout.
        """
        await self.events.start(timeout_seconds)

    async def stop_stream(self) -> None:
        await self.events.stop()

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        await self.close()

    async def close(self) -> None:
        try:
            await self.events.close()
        finally:
            try:
                await self._retries.close()
            finally:
                await self._http_client.close()
