"""The application-facing client uses a single CLIP session."""

import ssl
from collections.abc import AsyncGenerator
from types import TracebackType
from typing import Self

import httpx2

from hueify.clip import models as m
from hueify.clip.events import DEFAULT_EVENT_QUEUE_SIZE, ReconnectPolicy
from hueify.devices import Device
from hueify.entertainment.area import EntertainmentArea
from hueify.groups import Groups, Room, Zone
from hueify.handles import NativeCollection
from hueify.hueify import Hueify
from hueify.lights import Lights
from hueify.scenes import Scene, SmartScene
from hueify.sensors import (
    Button,
    LightLevelSensor,
    MotionSensor,
    Sensors,
    TemperatureSensor,
)


class Hue:
    """Discover and control a home. Entering the context performs no I/O.

    Use clip for typed CLIP envelopes and raw for literal JSON. The first
    watch or on_change subscription starts one SSE connection for this client.
    """

    def __init__(
        self,
        bridge_ip: str | None = None,
        app_key: str | None = None,
        client_key: str | None = None,
        *,
        reconnect: ReconnectPolicy | None = None,
        event_queue_size: int = DEFAULT_EVENT_QUEUE_SIZE,
        timeout: float | httpx2.Timeout | None = 10.0,
        verify_ssl: bool | ssl.SSLContext = False,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        clip = Hueify(
            bridge_ip,
            app_key,
            client_key,
            reconnect=reconnect,
            event_queue_size=event_queue_size,
            timeout=timeout,
            verify_ssl=verify_ssl,
            transport=transport,
        )
        self.clip = clip
        self.raw = clip.raw
        self.events = clip.events
        self.entertainment = NativeCollection[
            m.EntertainmentConfiguration,
            EntertainmentArea,
            m.EntertainmentConfigurationEvent,
        ](clip, EntertainmentArea, clip.entertainment)
        self.lights = Lights(clip)
        self.rooms = Groups[Room, m.RoomEvent](clip, Room)
        self.zones = Groups[Zone, m.ZoneEvent](clip, Zone)
        self.scenes = NativeCollection[m.Scene, Scene, m.SceneEvent](
            clip, Scene, clip.scenes
        )
        self.smart_scenes = NativeCollection[
            m.SmartScene, SmartScene, m.SmartSceneEvent
        ](clip, SmartScene, clip.smart_scenes)
        self.devices = NativeCollection[m.Device, Device, m.DeviceEvent](
            clip, Device, clip.devices
        )
        self.motions = Sensors[m.Motion, MotionSensor, m.MotionEvent](
            clip, MotionSensor, clip.motions
        )
        self.temperatures = Sensors[
            m.Temperature, TemperatureSensor, m.TemperatureEvent
        ](clip, TemperatureSensor, clip.temperatures)
        self.light_levels = Sensors[m.LightLevel, LightLevelSensor, m.LightLevelEvent](
            clip, LightLevelSensor, clip.light_levels
        )
        self.buttons = Sensors[m.Button, Button, m.ButtonEvent](
            clip, Button, clip.buttons
        )

    def watch(self) -> AsyncGenerator[m.HueEvent]:
        """Receive changes across all resource types, including firmware extensions."""
        return self.events.watch("*", m.HueEvent)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.close()

    async def close(self) -> None:
        await self.clip.close()
