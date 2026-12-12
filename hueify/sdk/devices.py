"""Device controls and sensor handles named through their owning device."""

from abc import ABC, abstractmethod

from hueify import models as m
from hueify.resources import DeviceNamespace, EnabledNamespace, MotionNamespace
from hueify.sdk.collections import Handle, NativeCollection, Reference
from hueify.sdk.operations import results, single, write


class Device(Handle[m.DeviceEvent]):
    kind = m.ResourceType.DEVICE
    event_model = m.DeviceEvent

    async def read(self) -> m.Device:
        return await single(self._service.get(self.id))

    async def rename(self, name: str) -> None:
        await write(self._service.rename(self.id, name))

    async def identify(self) -> None:
        await write(self._service.identify(self.id))

    @property
    def _service(self) -> DeviceNamespace:
        return self._clip.devices


class Sensor[R: m.OwnedResource, U: m.EnabledRequest, E: m.HueEvent](Handle[E], ABC):
    @property
    @abstractmethod
    def _service(self) -> EnabledNamespace[R, U]:
        """Identify the namespace with the matching update schema."""

    async def read(self) -> R:
        return await single(self._service.get(self.id))

    async def enable(self) -> None:
        await write(self._service.enable(self.id))

    async def disable(self) -> None:
        await write(self._service.disable(self.id))


class MotionSensor(Sensor[m.Motion, m.MotionUpdate, m.MotionEvent]):
    kind = m.ResourceType.MOTION
    event_model = m.MotionEvent

    async def set_sensitivity(self, value: int) -> None:
        await write(self._service.set_sensitivity(self.id, value))

    @property
    def _service(self) -> MotionNamespace:
        return self._clip.motions


class TemperatureSensor(Sensor[m.Temperature, m.EnabledUpdate, m.TemperatureEvent]):
    kind = m.ResourceType.TEMPERATURE
    event_model = m.TemperatureEvent

    @property
    def _service(self) -> EnabledNamespace[m.Temperature, m.EnabledUpdate]:
        return self._clip.temperatures


class LightLevelSensor(Sensor[m.LightLevel, m.EnabledUpdate, m.LightLevelEvent]):
    kind = m.ResourceType.LIGHT_LEVEL
    event_model = m.LightLevelEvent

    @property
    def _service(self) -> EnabledNamespace[m.LightLevel, m.EnabledUpdate]:
        return self._clip.light_levels


class Button(Handle[m.ButtonEvent]):
    kind = m.ResourceType.BUTTON
    event_model = m.ButtonEvent

    async def read(self) -> m.Button:
        endpoint = self._clip.buttons
        return await single(endpoint.get(self.id))


class Sensors[R: m.OwnedResource, H: Handle, E: m.HueEvent](NativeCollection[R, H, E]):
    async def _discover(self) -> list[Reference]:
        snapshots = await self.read_all()
        if not any(sensor.owner is not None for sensor in snapshots):
            return [Reference(sensor.id) for sensor in snapshots]
        endpoint = self._clip.devices
        devices = await results(endpoint.list())
        names = {device.id: device.name for device in devices}
        return [
            Reference(
                sensor.id,
                names.get(sensor.owner.rid) if sensor.owner is not None else None,
            )
            for sensor in snapshots
        ]
