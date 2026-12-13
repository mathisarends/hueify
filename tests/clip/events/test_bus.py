from uuid import UUID

import pytest

from hueify.clip.events.bus import EventBus
from hueify.clip.models import HueEvent, LightEvent, ResourceType, SceneEvent

LIGHT = LightEvent(id=UUID(int=1))
OTHER_LIGHT = LightEvent(id=UUID(int=2))
SCENE = SceneEvent(id=UUID(int=3))
UNKNOWN_SHAPE = HueEvent(id=UUID(int=4), type=ResourceType.LIGHT)


@pytest.mark.parametrize("capacity", [0, -1, 1.5, True])
def test_the_buffer_needs_a_positive_integer_capacity(capacity) -> None:
    with pytest.raises(ValueError, match="positive integer"):
        EventBus(capacity)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("kind", "model", "ids", "expected"),
    [
        ("light", HueEvent, None, [LIGHT, OTHER_LIGHT, UNKNOWN_SHAPE]),
        ("light", LightEvent, None, [LIGHT, OTHER_LIGHT]),
        ("light", LightEvent, {UUID(int=2)}, [OTHER_LIGHT]),
        ("*", HueEvent, None, [LIGHT, OTHER_LIGHT, SCENE, UNKNOWN_SHAPE]),
        ("*", SceneEvent, None, [SCENE]),
    ],
)
async def test_a_watcher_buffers_only_what_matches_its_filter(
    kind: str,
    model: type[HueEvent],
    ids: set[UUID] | None,
    expected: list[HueEvent],
) -> None:
    bus = EventBus()
    watcher = bus.watch(kind, model, resource_ids=ids)

    for event in (LIGHT, OTHER_LIGHT, SCENE, UNKNOWN_SHAPE):
        bus.offer(event)

    assert bus.pending == len(expected)
    assert [await watcher.get() for _ in expected] == expected
    assert bus.pending == 0


def test_events_without_a_watcher_take_up_no_room() -> None:
    bus = EventBus(capacity=1)
    bus.watch(ResourceType.SCENE, SceneEvent)

    for event in (LIGHT, OTHER_LIGHT):
        bus.offer(event)

    assert bus.pending == 0
