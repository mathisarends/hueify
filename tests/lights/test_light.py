import json
from datetime import timedelta
from uuid import UUID

import pytest

from hueify import Color, Hue


@pytest.mark.asyncio
async def test_by_id_is_local_and_controls_use_one_write(hue: Hue, wire) -> None:
    light = hue.lights.by_id(str(UUID(int=1)))
    assert light.name is None
    assert wire.requests == []
    wire.send()
    assert (
        await light.on(
            brightness=60, color=Color.kelvin(2700), fade=timedelta(milliseconds=500)
        )
        is None
    )
    wire.send()
    await light.set(brightness=0, fade=0)
    wire.send()
    await light.off(fade=1.5)
    assert wire.paths == [f"light/{light.id}"] * 3
    assert [json.loads(r.content) for r in wire.requests] == [
        {
            "on": {"on": True},
            "dimming": {"brightness": 60},
            "color_temperature": {"mirek": 370},
            "dynamics": {"duration": 500},
        },
        {"dimming": {"brightness": 0}, "dynamics": {"duration": 0}},
        {"on": {"on": False}, "dynamics": {"duration": 1500}},
    ]


@pytest.mark.asyncio
async def test_toggle_uses_fresh_state_and_color_does_not_send_temperature(
    hue: Hue, wire, lamp
) -> None:
    desk = hue.lights.by_id(lamp["id"])
    wire.send(lamp)
    wire.send()
    await desk.toggle()
    wire.send()
    await desk.set(color=Color.xy(0.5, 0.4))
    assert [r.method for r in wire.requests] == ["GET", "PUT", "PUT"]
    assert json.loads(wire.requests[1].content) == {"on": {"on": False}}
    assert json.loads(wire.requests[2].content) == {
        "color": {"xy": {"x": 0.5, "y": 0.4}}
    }


@pytest.mark.asyncio
async def test_light_snapshots_and_optional_device_connectivity(
    hue: Hue, wire, lamp
) -> None:
    wire.send(lamp)
    (state,) = await hue.lights.read_all()
    assert state.brightness == 35
    assert state.color == Color.kelvin(2703)
    assert state.reachable is None
    assert state.capabilities.supports_temperature
    wire.send(lamp)
    wire.send(
        {
            "id": str(UUID(int=9)),
            "type": "zigbee_connectivity",
            "owner": lamp["owner"],
            "status": "connected",
        }
    )
    desk = hue.lights.by_id(state.id)
    snapshot = await desk.read(include_reachability=True)
    assert snapshot.reachable is True
    assert wire.paths == ["light", f"light/{desk.id}", "zigbee_connectivity"]


@pytest.mark.asyncio
async def test_effect_and_relative_steps(hue: Hue, wire) -> None:
    light = hue.lights.by_id(UUID(int=1))
    wire.send()
    await light.effect("candle", speed=0.4)
    wire.send()
    await light.stop_effect()
    wire.send()
    await light.brighten(15)
    wire.send()
    await light.dim(5)
    bodies = [json.loads(r.content) for r in wire.requests]
    assert bodies[0]["effects_v2"]["action"] == {
        "effect": "candle",
        "parameters": {"speed": 0.4},
    }
    assert bodies[1] == {"effects_v2": {"action": {"effect": "no_effect"}}}
    assert bodies[2] == {"dimming_delta": {"action": "up", "brightness_delta": 15}}
    assert bodies[3] == {"dimming_delta": {"action": "down", "brightness_delta": 5}}


@pytest.mark.asyncio
async def test_invalid_settings_do_not_write(hue: Hue, wire) -> None:
    desk = hue.lights.by_id(UUID(int=1))
    with pytest.raises(ValueError):
        await desk.on(brightness=101)
    with pytest.raises(ValueError):
        await desk.set()
    with pytest.raises(ValueError):
        await desk.off(fade=-1)
    assert wire.requests == []
