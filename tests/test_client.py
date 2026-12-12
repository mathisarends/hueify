import json
from collections.abc import AsyncGenerator
from typing import assert_type
from uuid import UUID

import pytest

from hueify import (
    Color,
    GroupState,
    Hue,
    Light,
    LightState,
    MotionSensor,
    Room,
    Scene,
    Zone,
)
from hueify.clip import models as m


@pytest.mark.asyncio
async def test_registry_preserves_typed_endpoints_and_rejects_duplicates(
    hue: Hue,
) -> None:
    registry = hue.clip.resources
    assert registry[m.ResourceType.LIGHT] is hue.clip.lights
    assert registry["motion"] is hue.clip.motions
    with pytest.raises(ValueError, match="Duplicate namespace for light"):
        registry.register(hue.clip.lights)
    assert registry["light"] is hue.clip.lights


@pytest.mark.asyncio
async def test_public_sdk_types_and_shared_client(hue: Hue, wire, lamp, office) -> None:
    assert not hue.events.running
    assert hue.clip.events is hue.events
    assert hue.clip.raw is hue.raw

    wire.send(office)
    room = assert_type(await hue.rooms.by_name("Office"), Room)
    wire.send(office)
    wire.send(lamp)
    desk = assert_type(await room.lights.by_name("Desk"), Light)
    wire.send()
    await desk.on(brightness=80, color=Color.kelvin(4000), fade=2)
    wire.send(lamp)
    state = assert_type(await desk.read(), LightState)
    assert state.brightness == 35

    wire.send()
    await room.off(fade=5)
    assert wire.paths == [
        "room",
        f"room/{room.id}",
        "light",
        f"light/{desk.id}",
        f"light/{desk.id}",
        f"grouped_light/{UUID(int=4)}",
    ]

    assert_type(hue.zones.by_id(UUID(int=1)), Zone)
    assert_type(hue.scenes.by_id(UUID(int=1)), Scene)
    assert_type(hue.motions.by_id(UUID(int=1)), MotionSensor)
    assert_type(hue.motions.watch(), AsyncGenerator[m.MotionEvent])
    assert_type(desk.watch(), AsyncGenerator[m.LightEvent])
    assert_type(hue.lights.watch(), AsyncGenerator[m.LightEvent])
    assert_type(hue.watch(), AsyncGenerator[m.HueEvent])

    wire.send()
    assert assert_type(await hue.lights.list(), list[Light]) == []
    wire.send()
    assert assert_type(await hue.lights.read_all(), list[LightState]) == []
    wire.send(office)
    wire.send({"type": "grouped_light", "id": str(UUID(int=4)), "on": {"on": False}})
    states = assert_type(await hue.rooms.read_all(), list[GroupState])
    assert states[0].is_on is False


@pytest.mark.asyncio
async def test_raw_native_and_checked_paths_stay_distinct(hue: Hue, wire, lamp) -> None:
    wire.send(lamp, error="partial")
    response = assert_type(await hue.clip.lights.list(), m.HueApiResponse[m.Light])
    assert isinstance(response.data[0], m.Light)
    assert response.errors[0].description == "partial"
    wire.send({"future": None})
    assert (await hue.raw.get("future"))["data"] == [{"future": None}]
    wire.send(error="unavailable")
    result = await hue.raw.put("light/desk", {"future": None})
    assert result["errors"][0]["description"] == "unavailable"
    assert json.loads(wire.requests[-1].content) == {"future": None}
    assert wire.requests[-1].headers["hue-application-key"] == "a" * 40
    wire.send()
    await hue.raw.post("future", {"configuration": {"extra": True}})
    wire.send()
    await hue.raw.delete("future/id")
    assert [r.method for r in wire.requests] == ["GET", "GET", "PUT", "POST", "DELETE"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "path",
    [
        "../light",
        "%2e%2e/foo",
        "/light",
        "https://other.invalid",
        "light?query",
        "light//id",
        "",
    ],
)
async def test_invalid_raw_write_never_reaches_transport(
    hue: Hue, wire, path: str
) -> None:
    with pytest.raises(ValueError):
        await hue.raw.put(path, {})
    assert wire.requests == []
