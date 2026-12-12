import json
from uuid import UUID

import pytest

from hueify import Hue, Scene


@pytest.mark.asyncio
async def test_scoped_activation_selects_the_scene_in_the_room(
    hue: Hue, wire, office
) -> None:
    room = hue.rooms.by_id(office["id"])
    focus = {
        "id": str(UUID(int=5)),
        "type": "scene",
        "metadata": {"name": "Focus"},
        "group": {"rtype": "room", "rid": office["id"]},
    }
    other = {
        **focus,
        "id": str(UUID(int=6)),
        "group": {"rtype": "zone", "rid": str(UUID(int=8))},
    }
    wire.send(focus, other)
    scene = await room.scenes.by_name("Focus")
    assert isinstance(scene, Scene)
    wire.send(other, focus)
    wire.send()
    await room.activate_scene("focus", fade=2, brightness=50, dynamic=True)
    assert wire.paths == ["scene", "scene", f"scene/{scene.id}"]
    assert json.loads(wire.requests[-1].content) == {
        "recall": {
            "action": "dynamic_palette",
            "duration": 2000,
            "dimming": {"brightness": 50},
        }
    }


@pytest.mark.asyncio
async def test_smart_scene_activation(hue: Hue, wire) -> None:
    scene = hue.smart_scenes.by_id(UUID(int=2))
    wire.send()
    await scene.activate()
    wire.send()
    await scene.deactivate()
    assert [json.loads(r.content) for r in wire.requests] == [
        {"recall": {"action": "activate"}},
        {"recall": {"action": "deactivate"}},
    ]
