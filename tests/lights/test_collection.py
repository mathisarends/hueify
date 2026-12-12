import asyncio
from contextlib import aclosing
from unittest.mock import patch
from uuid import UUID

import pytest

from hueify import Hue, LightEvent, ResourceNotFoundError


@pytest.fixture
def stranger(lamp) -> dict:
    """A light with the same name in a different room."""
    return {
        **lamp,
        "id": str(UUID(int=5)),
        "owner": {"rid": str(UUID(int=6)), "rtype": "device"},
    }


@pytest.mark.asyncio
async def test_naming_a_room_settles_a_repeated_name(
    hue: Hue, wire, lamp, stranger, office
) -> None:
    wire.send(office)
    wire.send(stranger, lamp)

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
    hue: Hue, wire, lamp, stranger, office
) -> None:
    room = hue.rooms.by_id(office["id"])
    wire.send(office)
    wire.send(stranger, lamp)
    (desk,) = await room.lights.list()
    wire.send(office)
    wire.send(stranger, lamp)
    (state,) = await room.lights.read_all()

    assert str(desk.id) == lamp["id"]
    assert state.id == desk.id
    assert state.brightness == 35


@pytest.mark.asyncio
async def test_a_zone_lists_its_lights_directly(
    hue: Hue, wire, lamp, stranger, office
) -> None:
    children = [{"rid": lamp["id"], "rtype": "light"}]
    wire.send({**office, "type": "zone", "children": children})
    wire.send(stranger, lamp)

    (desk,) = await hue.zones.by_id(office["id"]).lights.list()

    assert str(desk.id) == lamp["id"]


@pytest.mark.asyncio
async def test_a_room_follows_the_changes_of_its_own_lights(
    hue: Hue, wire, lamp, stranger, office
) -> None:
    own = LightEvent(id=UUID(lamp["id"]))
    foreign = LightEvent(id=UUID(stranger["id"]))

    async def published(*args: object):
        for event in (foreign, own, foreign, own):
            yield event

    wire.send(office)
    wire.send(stranger, lamp)
    with patch.object(hue.events, "watch", side_effect=published):
        async with (
            asyncio.timeout(1),
            aclosing(hue.rooms.by_id(office["id"]).lights.watch()) as changes,
        ):
            assert [event async for event in changes] == [own, own]
