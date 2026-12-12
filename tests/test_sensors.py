from typing import assert_type
from uuid import UUID

import pytest

from hueify import AmbiguousResourceError, Hue
from hueify.clip import models as m

HALL_ID = UUID(int=2)


def owned(kind: str, number: int, **state: object) -> dict:
    return {
        "id": str(UUID(int=number)),
        "type": kind,
        "owner": {"rid": str(HALL_ID), "rtype": "device"},
        **state,
    }


@pytest.fixture
def hall() -> dict:
    return {"id": str(HALL_ID), "type": "device", "metadata": {"name": "Hall"}}


@pytest.mark.asyncio
async def test_a_sensor_goes_by_the_name_of_its_device(hue: Hue, wire, hall) -> None:
    motion = owned("motion", 1, motion={"motion": True})
    wire.send(motion, {**motion, "id": str(UUID(int=3)), "owner": None})
    wire.send(hall)
    sensor = await hue.motion_sensors.by_name("Hall")
    assert wire.paths == ["motion", "device"]

    wire.send(motion)
    state = assert_type(await sensor.read(), m.Motion)
    assert state.detected is True


@pytest.mark.asyncio
async def test_motion_sensor_commands(hue: Hue, wire) -> None:
    sensor = hue.motion_sensors.by_id(UUID(int=1))
    wire.send()
    await sensor.enable()
    wire.send()
    await sensor.set_sensitivity(0)
    wire.send()
    await sensor.disable()
    with pytest.raises(ValueError):
        await sensor.set_sensitivity(-1)

    assert wire.paths == [f"motion/{sensor.id}"] * 3
    assert wire.written == [
        {"enabled": True},
        {"sensitivity": {"sensitivity": 0}},
        {"enabled": False},
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("sensors", "kind"),
    [("temperature_sensors", "temperature"), ("light_level_sensors", "light_level")],
)
async def test_other_sensors_switch_the_same_way(
    hue: Hue, wire, sensors: str, kind: str
) -> None:
    sensor = getattr(hue, sensors).by_id(UUID(int=1))
    wire.send()
    await sensor.disable()
    assert wire.paths == [f"{kind}/{sensor.id}"]
    assert wire.written == [{"enabled": False}]


@pytest.mark.asyncio
async def test_reading_every_sensor_needs_no_device_names(hue: Hue, wire) -> None:
    wire.send(owned("temperature", 1, temperature={"temperature": 21.5}))
    wire.send(owned("light_level", 2, light={"light_level": 20001}))

    temperatures = assert_type(
        await hue.temperature_sensors.read_all(), list[m.Temperature]
    )
    light_levels = assert_type(
        await hue.light_level_sensors.read_all(), list[m.LightLevel]
    )

    assert [state.celsius for state in temperatures] == [21.5]
    assert [state.lux for state in light_levels] == [pytest.approx(100)]
    assert wire.paths == ["temperature", "light_level"]


@pytest.mark.asyncio
async def test_a_switch_distinguishes_its_buttons_by_control(
    hue: Hue, wire, hall
) -> None:
    upper = owned("button", 1, metadata={"control_id": 1})
    lower = owned("button", 3, metadata={"control_id": 2})

    wire.send(upper, lower)
    wire.send(hall)
    with pytest.raises(AmbiguousResourceError, match="Pass control or choose an ID"):
        await hue.buttons.by_name("Hall")

    wire.send(upper, lower)
    wire.send(hall)
    button = await hue.buttons.by_name("Hall", control=2)
    assert button.id == UUID(int=3)
    assert button.control == 2
    assert hue.buttons.by_id(button.id).control is None
