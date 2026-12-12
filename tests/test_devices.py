import json
from typing import assert_type
from uuid import UUID

import pytest

from hueify import Hue, Motion, Temperature


@pytest.mark.asyncio
async def test_sensor_names_are_resolved_by_device_in_bulk(hue: Hue, wire) -> None:
    motion = {
        "id": str(UUID(int=1)),
        "type": "motion",
        "motion": {"motion": True},
        "owner": {"rid": str(UUID(int=2)), "rtype": "device"},
    }
    wire.send(motion, {**motion, "id": str(UUID(int=3)), "owner": None})
    wire.send({"id": str(UUID(int=2)), "type": "device", "metadata": {"name": "Hall"}})
    sensor = await hue.motions.by_name("Hall")
    assert wire.paths == ["motion", "device"]
    wire.send(motion)
    state = assert_type(await sensor.read(), Motion)
    assert state.detected is True
    wire.send()
    await sensor.enable()
    wire.send()
    await sensor.set_sensitivity(0)
    wire.send()
    await sensor.disable()
    assert [json.loads(r.content) for r in wire.requests[-3:]] == [
        {"enabled": True},
        {"sensitivity": {"sensitivity": 0}},
        {"enabled": False},
    ]


@pytest.mark.asyncio
async def test_temperature_states_do_not_fetch_device_names(hue: Hue, wire) -> None:
    wire.send(
        {
            "id": str(UUID(int=1)),
            "type": "temperature",
            "temperature": {"temperature": 21.5},
            "owner": {"rid": str(UUID(int=3)), "rtype": "device"},
        }
    )
    states = assert_type(await hue.temperatures.read_all(), list[Temperature])
    assert states[0].celsius == 21.5
    assert wire.paths == ["temperature"]


@pytest.mark.asyncio
async def test_device_controls(hue: Hue, wire) -> None:
    wire.send({"id": str(UUID(int=2)), "type": "device", "metadata": {"name": "Desk"}})
    device = await hue.devices.by_name("Desk")
    wire.send()
    await device.rename("Workbench")
    wire.send()
    await device.identify()
    assert [json.loads(r.content) for r in wire.requests[-2:]] == [
        {"metadata": {"name": "Workbench"}},
        {"identify": {"action": "identify"}},
    ]
