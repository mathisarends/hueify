from uuid import UUID

import pytest

from hueify import Hue, ResourceNotFoundError


@pytest.fixture
def same_name_in_another_room(lamp) -> dict:
    return {
        **lamp,
        "id": str(UUID(int=5)),
        "owner": {"rid": str(UUID(int=6)), "rtype": "device"},
    }


@pytest.mark.asyncio
async def test_naming_a_room_settles_a_repeated_name(
    hue: Hue, wire, lamp, same_name_in_another_room, office
) -> None:
    wire.send(office)
    wire.send(same_name_in_another_room, lamp)

    desk = await hue.lights.by_name("Desk", room="office")

    assert str(desk.id) == lamp["id"]
    assert wire.paths == ["room", "light"]


@pytest.mark.asyncio
async def test_an_unknown_room_is_reported_before_lights_are_read(
    hue: Hue, wire, office
) -> None:
    wire.send(office)
    with pytest.raises(ResourceNotFoundError, match="No room named 'Attic'"):
        await hue.lights.by_name("Desk", room="Attic")
    assert wire.paths == ["room"]


@pytest.mark.asyncio
async def test_a_room_owns_the_lights_of_its_devices(
    hue: Hue, wire, lamp, same_name_in_another_room, office
) -> None:
    room = hue.rooms.by_id(office["id"])
    wire.send(office)
    wire.send(same_name_in_another_room, lamp)
    (desk,) = await room.lights.list()
    wire.send(office)
    wire.send(same_name_in_another_room, lamp)
    (state,) = await room.lights.read_all()

    assert str(desk.id) == lamp["id"]
    assert state.id == desk.id
    assert state.brightness == 35


@pytest.mark.asyncio
async def test_a_zone_lists_its_lights_directly(
    hue: Hue, wire, lamp, same_name_in_another_room, office
) -> None:
    children = [{"rid": lamp["id"], "rtype": "light"}]
    wire.send({**office, "type": "zone", "children": children})
    wire.send(same_name_in_another_room, lamp)

    (desk,) = await hue.zones.by_id(office["id"]).lights.list()

    assert str(desk.id) == lamp["id"]
