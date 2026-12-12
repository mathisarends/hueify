"""Devices: the physical products behind lights and sensors."""

from hueify.clip import models as m
from hueify.handles import Handle, single, write
from hueify.resources import DeviceNamespace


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
