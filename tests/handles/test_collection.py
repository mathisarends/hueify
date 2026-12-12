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
    assert wire.methods == ["GET"] * 3


@pytest.mark.asyncio
async def test_a_failed_lookup_lists_the_known_names(hue: Hue, wire, lamp) -> None:
    wire.send(lamp, {**lamp, "metadata": {"name": "Shelf"}})
    with pytest.raises(ResourceNotFoundError, match="Known names: Desk, Shelf"):
        await hue.lights.by_name("Sofa")
    wire.send()
    with pytest.raises(ResourceNotFoundError, match="Known names: none"):
        await hue.scenes.by_name("Focus")


@pytest.mark.asyncio
async def test_invalid_id_is_local(hue: Hue, wire) -> None:
    with pytest.raises(ValueError):
        hue.lights.by_id("Desk")
    assert wire.requests == []
