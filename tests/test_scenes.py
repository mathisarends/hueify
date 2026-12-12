from uuid import UUID

import pytest

from hueify import AmbiguousResourceError, Hue, ResourceNotFoundError


@pytest.fixture
def focus(office) -> dict:
    return {
        "id": str(UUID(int=5)),
        "type": "scene",
        "metadata": {"name": "Focus"},
        "group": {"rtype": "room", "rid": office["id"]},
    }


@pytest.fixture
def focus_elsewhere(focus) -> dict:
    """A scene with the same name in a zone."""
    return {
        **focus,
        "id": str(UUID(int=6)),
        "group": {"rtype": "zone", "rid": str(UUID(int=8))},
    }


@pytest.mark.asyncio
async def test_a_room_activates_its_own_scene_by_name(
    hue: Hue, wire, office, focus, focus_elsewhere
) -> None:
    room = hue.rooms.by_id(office["id"])
    wire.send(focus_elsewhere, focus)
    wire.send()

    await room.activate_scene("focus", fade=2, brightness=50, dynamic=True)

    assert wire.paths == ["scene", f"scene/{focus['id']}"]
    assert wire.written == [
        {
            "recall": {
                "action": "dynamic_palette",
                "duration": 2000,
                "dimming": {"brightness": 50},
            }
        }
    ]


@pytest.mark.asyncio
async def test_a_missing_scene_writes_nothing(
    hue: Hue, wire, office, focus_elsewhere
) -> None:
    wire.send(focus_elsewhere)
    with pytest.raises(ResourceNotFoundError, match="No scene named 'Focus'"):
        await hue.rooms.by_id(office["id"]).activate_scene("Focus")
    assert wire.methods == ["GET"]


@pytest.mark.asyncio
async def test_scene_names_repeat_across_the_bridge(
    hue: Hue, wire, office, focus, focus_elsewhere
) -> None:
    wire.send(focus, focus_elsewhere)
    with pytest.raises(AmbiguousResourceError):
        await hue.scenes.by_name("Focus")

    wire.send(focus, focus_elsewhere)
    (scene,) = await hue.rooms.by_id(office["id"]).scenes.read_all()
    assert str(scene.id) == focus["id"]


@pytest.mark.asyncio
async def test_a_plain_activation_sends_nothing_else(hue: Hue, wire) -> None:
    wire.send()
    await hue.scenes.by_id(UUID(int=5)).activate()
    assert wire.written == [{"recall": {"action": "active"}}]


@pytest.mark.asyncio
async def test_smart_scene_activation(hue: Hue, wire) -> None:
    scene = hue.smart_scenes.by_id(UUID(int=2))
    wire.send()
    await scene.activate()
    wire.send()
    await scene.deactivate()
    assert wire.paths == [f"smart_scene/{scene.id}"] * 2
    assert wire.written == [
        {"recall": {"action": "activate"}},
        {"recall": {"action": "deactivate"}},
    ]
