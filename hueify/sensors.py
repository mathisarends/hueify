"""Sensors and buttons. They have no name of their own and go by their device."""

from __future__ import annotations

import builtins
from abc import abstractmethod
from uuid import UUID

from hueify.clip import ClipClient, Endpoint, WritableEndpoint
from hueify.clip import models as m
from hueify.handles import (
    Collection,
    Handle,
    ModelHandle,
    exact_match,
    results,
    write,
)


class Sensor[R: m.OwnedResource, U: m.EnabledRequest, E: m.HueEvent](ModelHandle[R, E]):
    """A sensor that can be switched off, for example to pause an automation."""

    update_model: type[U]

    async def enable(self) -> None:
        await self._update(self.update_model(enabled=True))

    async def disable(self) -> None:
        await self._update(self.update_model(enabled=False))

    async def _update(self, update: U) -> None:
        await write(self._endpoint.update(self.id, update))

    @property
    @abstractmethod
    def _endpoint(self) -> WritableEndpoint[R, U]:
        """The endpoint that serves this kind of sensor."""


class MotionSensor(Sensor[m.Motion, m.MotionUpdate, m.MotionEvent]):
    kind = m.ResourceType.MOTION
    event_model = m.MotionEvent
    update_model = m.MotionUpdate

    async def set_sensitivity(self, value: int) -> None:
        """Set a level between 0 and the ``sensitivity_max`` of the sensor."""
        sensitivity = m.MotionSensitivityUpdate(sensitivity=value)
        await self._update(m.MotionUpdate(sensitivity=sensitivity))

    @property
    def _endpoint(self) -> WritableEndpoint[m.Motion, m.MotionUpdate]:
        return self._clip.motions


class TemperatureSensor(Sensor[m.Temperature, m.EnabledUpdate, m.TemperatureEvent]):
    kind = m.ResourceType.TEMPERATURE
    event_model = m.TemperatureEvent
    update_model = m.EnabledUpdate

    @property
    def _endpoint(self) -> WritableEndpoint[m.Temperature, m.EnabledUpdate]:
        return self._clip.temperatures


class LightLevelSensor(Sensor[m.LightLevel, m.EnabledUpdate, m.LightLevelEvent]):
    kind = m.ResourceType.LIGHT_LEVEL
    event_model = m.LightLevelEvent
    update_model = m.EnabledUpdate

    @property
    def _endpoint(self) -> WritableEndpoint[m.LightLevel, m.EnabledUpdate]:
        return self._clip.light_levels


class Button(ModelHandle[m.Button, m.ButtonEvent]):
    """One key of a switch. A dimmer switch has four."""

    kind = m.ResourceType.BUTTON
    event_model = m.ButtonEvent

    def __init__(
        self,
        clip: ClipClient,
        resource_id: UUID,
        name: str | None = None,
        *,
        control: int | None = None,
    ) -> None:
        super().__init__(clip, resource_id, name)
        self._control = control

    @property
    def control(self) -> int | None:
        """The position on the device, counted from 1, if the lookup returned it."""
        return self._control

    @property
    def _endpoint(self) -> Endpoint[m.Button]:
        return self._clip.buttons


class _OwnedCollection[H: Handle, R: m.OwnedResource, E: m.HueEvent](
    Collection[H, R, E]
):
    def __init__(
        self, clip: ClipClient, handle: type[H], endpoint: Endpoint[R]
    ) -> None:
        super().__init__(clip, handle)
        self._endpoint = endpoint

    async def list(self) -> builtins.list[H]:
        resources = await self.read_all()
        devices = await results(self._clip.devices.list())
        names = {device.id: device.name for device in devices}
        return [
            self._bind(item, names.get(item.owner.rid) if item.owner else None)
            for item in resources
        ]

    async def read_all(self) -> builtins.list[R]:
        return await results(self._endpoint.list())

    def _bind(self, resource: R, name: str | None) -> H:
        return self._handle(self._clip, resource.id, name)


class MotionSensors(_OwnedCollection[MotionSensor, m.Motion, m.MotionEvent]):
    def __init__(self, clip: ClipClient) -> None:
        super().__init__(clip, MotionSensor, clip.motions)


class TemperatureSensors(
    _OwnedCollection[TemperatureSensor, m.Temperature, m.TemperatureEvent]
):
    def __init__(self, clip: ClipClient) -> None:
        super().__init__(clip, TemperatureSensor, clip.temperatures)


class LightLevelSensors(
    _OwnedCollection[LightLevelSensor, m.LightLevel, m.LightLevelEvent]
):
    def __init__(self, clip: ClipClient) -> None:
        super().__init__(clip, LightLevelSensor, clip.light_levels)


class Buttons(_OwnedCollection[Button, m.Button, m.ButtonEvent]):
    def __init__(self, clip: ClipClient) -> None:
        super().__init__(clip, Button, clip.buttons)

    async def by_name(self, name: str, *, control: int | None = None) -> Button:
        """Find a button by its device. Pass control if the device has several."""
        buttons = await self.list()
        if control is not None:
            buttons = [button for button in buttons if button.control == control]
        return exact_match(
            name,
            buttons,
            kind=m.ResourceType.BUTTON,
            advice="Pass control or choose an ID",
        )

    def _bind(self, resource: m.Button, name: str | None) -> Button:
        control = resource.metadata.control_id if resource.metadata else None
        return Button(self._clip, resource.id, name, control=control)
