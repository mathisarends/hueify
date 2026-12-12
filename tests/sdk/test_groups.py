import json
from uuid import UUID

import pytest

from hueify import Hue, LightControl, UnsupportedCapabilityError


async def cozy(target: LightControl) -> None:
    await target.on(brightness=30, fade=1)


@pytest.mark.asyncio
async def test_room_commands_reuse_discovered_service_and_refresh_state(
    hue: Hue, wire, office
) -> None:
    wire.send(office)
    room = await hue.rooms.by_name("Office")
    wire.send()
    await cozy(room)
    wire.send()
    await room.off()
    service = f"grouped_light/{UUID(int=4)}"
    assert wire.paths == ["room", service, service]
    wire.send(office)
    wire.send({"id": str(UUID(int=4)), "type": "grouped_light", "on": {"on": False}})
    state = await room.read()
    assert state.id == room.id
    assert state.is_on is False
    assert wire.paths[-2:] == [f"room/{room.id}", service]


@pytest.mark.asyncio
async def test_zone_resolves_once_and_matches_light_children(
    hue: Hue, wire, office, lamp
) -> None:
    data = {
        **office,
        "type": "zone",
        "children": [{"rid": lamp["id"], "rtype": "light"}],
    }
    zone = hue.zones.by_id(office["id"])
    wire.send(data)
    wire.send()
    await cozy(zone)
    wire.send()
    await zone.dim(10)
    wire.send(data)
    wire.send(lamp)
    (desk,) = await zone.lights.list()
    assert str(desk.id) == lamp["id"]
    assert wire.paths == [
        f"zone/{zone.id}",
        f"grouped_light/{UUID(int=4)}",
        f"grouped_light/{UUID(int=4)}",
        f"zone/{zone.id}",
        "light",
    ]
    assert json.loads(wire.requests[1].content)["dynamics"] == {"duration": 1000}


@pytest.mark.asyncio
async def test_missing_service_does_not_send_a_command(hue: Hue, wire, office) -> None:
    room = hue.rooms.by_id(office["id"])
    wire.send({**office, "services": []})
    with pytest.raises(UnsupportedCapabilityError, match="Office"):
        await room.on()
    assert wire.paths == [f"room/{room.id}"]
