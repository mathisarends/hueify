"""The client that applications use."""

import ssl
from types import TracebackType
from typing import Self

import httpx2

from hueify.clip import ClipClient, HueEvent, ReconnectPolicy, Watch
from hueify.clip.events import DEFAULT_EVENT_QUEUE_SIZE
from hueify.credentials import load_credentials
from hueify.devices import Devices
from hueify.entertainment import EntertainmentAreas
from hueify.groups import Groups, Home, Rooms, Zones
from hueify.lights import Lights
from hueify.scenes import Scenes, SmartScenes
from hueify.sensors import (
    Buttons,
    LightLevelSensors,
    MotionSensors,
    TemperatureSensors,
)


class Hue:
    """Find and control everything on one Hue bridge.

    Credentials come from the arguments, then from ``HUE_BRIDGE_IP`` and
    ``HUE_APP_KEY`` in the environment or a ``.env`` file. Only entertainment
    streaming needs ``HUE_CLIENT_KEY``.

    Creating a client sends nothing. All handles share its connection, and the
    first ``watch`` opens the one event stream. ``events`` controls and observes
    that stream. ``clip`` gives access to resources without a handle and to
    filtered watches, ``raw`` to plain JSON.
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
        clip = ClipClient(
            load_credentials(bridge_ip, app_key, client_key),
            reconnect=reconnect,
            event_queue_size=event_queue_size,
            timeout=timeout,
            verify_ssl=verify_ssl,
            transport=transport,
        )
        self.clip = clip
        self.raw = clip.raw
        self.events = clip.events

        self.home = Home(clip)
        self.lights = Lights(clip)
        self.rooms = Rooms(clip)
        self.zones = Zones(clip)
        self.groups = Groups(clip)
        self.scenes = Scenes(clip)
        self.smart_scenes = SmartScenes(clip)
        self.devices = Devices(clip)
        self.buttons = Buttons(clip)
        self.motion_sensors = MotionSensors(clip)
        self.temperature_sensors = TemperatureSensors(clip)
        self.light_level_sensors = LightLevelSensors(clip)
        self.entertainment = EntertainmentAreas(clip)

    def watch(self) -> Watch[HueEvent]:
        """Iterate over the changes of every resource on the bridge."""
        return self.events.watch("*", HueEvent)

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
