from uuid import UUID

import pytest

from hueify import AmbiguousResourceError, Hue, ResourceNotFoundError


@pytest.mark.asyncio
async def test_exact_name_or_error_never_guesses(hue: Hue, wire, lamp) -> None:
    wire.send(lamp)
    desk = await hue.lights.by_name(" dESK ")
    assert desk.name == "Desk"
    wire.send(lamp)
    with pytest.raises(ResourceNotFoundError, match="Desk"):
        await hue.lights.by_name("Deskk")
    wire.send(lamp, {**lamp, "id": str(UUID(int=5))})
    with pytest.raises(AmbiguousResourceError) as caught:
        await hue.lights.by_name("Desk")
    assert caught.value.candidates == (UUID(int=1), UUID(int=5))
    assert [r.method for r in wire.requests] == ["GET"] * 3


@pytest.mark.asyncio
async def test_qualified_light_lookup_uses_one_room_and_one_light_collection(
    hue: Hue, wire, lamp, office
) -> None:
    wire.send(office)
    wire.send(
        lamp,
        {
            **lamp,
            "id": str(UUID(int=5)),
            "owner": {"rid": str(UUID(int=6)), "rtype": "device"},
        },
    )
    desk = await hue.lights.by_name("Desk", room="Office")
    assert desk.id == UUID(int=1)
    assert wire.paths == ["room", "light"]


@pytest.mark.asyncio
async def test_invalid_id_is_local(hue: Hue, wire) -> None:
    with pytest.raises(ValueError):
        hue.lights.by_id("Desk")
    assert wire.requests == []
