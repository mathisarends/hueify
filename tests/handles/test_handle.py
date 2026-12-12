from uuid import UUID

import pytest

from hueify import Hue


@pytest.mark.asyncio
async def test_handles_of_one_resource_are_interchangeable(
    hue: Hue, wire, lamp
) -> None:
    wire.send(lamp)
    desk = await hue.lights.by_name("Desk")
    same = hue.lights.by_id(lamp["id"])

    assert desk == same
    assert {desk, same} == {desk}
    assert desk != hue.lights.by_id(UUID(int=9))
    assert desk != hue.scenes.by_id(lamp["id"])
    assert desk != lamp["id"]


@pytest.mark.asyncio
async def test_a_handle_shows_what_it_addresses(hue: Hue, wire, lamp) -> None:
    wire.send(lamp)
    (desk,) = await hue.lights.list()

    assert repr(desk) == f"Light(id='{lamp['id']}', name='Desk')"
    assert repr(hue.rooms.by_id(UUID(int=3))) == f"Room(id='{UUID(int=3)}', name=None)"
