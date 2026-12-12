"""Devices: the physical products behind lights and sensors."""

from hueify.clip import ClipClient, WritableEndpoint
from hueify.clip import models as m
from hueify.handles import ModelCollection, ModelHandle, write


class Device(ModelHandle[m.Device, m.DeviceEvent]):
    kind = m.ResourceType.DEVICE
    event_model = m.DeviceEvent

    async def rename(self, name: str) -> None:
        update = m.DeviceUpdate(metadata=m.MetadataUpdate(name=name))
        await write(self._endpoint.update(self.id, update))

    async def identify(self) -> None:
        """Let the device blink or beep so that you can spot it."""
        update = m.DeviceUpdate(identify=m.IdentifyAction())
        await write(self._endpoint.update(self.id, update))

    @property
    def _endpoint(self) -> WritableEndpoint[m.Device, m.DeviceUpdate]:
        return self._clip.devices


class Devices(ModelCollection[Device, m.Device, m.DeviceEvent]):
    """All devices of the bridge, including the bridge itself."""

    def __init__(self, clip: ClipClient) -> None:
        super().__init__(clip, Device, clip.devices)
