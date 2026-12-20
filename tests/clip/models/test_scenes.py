import pytest
from pydantic import ValidationError

from hueify.clip import models as m

ROOM = {"rid": "00000000-0000-0000-0000-000000000001", "rtype": "room"}
DEVICE = {"rid": "00000000-0000-0000-0000-000000000002", "rtype": "device"}


def test_scene_creation_requires_its_group_and_actions() -> None:
    with pytest.raises(ValidationError):
        m.SceneCreate(metadata=m.SceneMetadata(name="Focus"))


@pytest.mark.parametrize(
    ("group", "actions", "message"),
    [
        (DEVICE, [], "belongs to a room or zone"),
        (ROOM, [{"target": DEVICE, "action": {}}], "actions target lights"),
    ],
)
def test_a_scene_sets_the_lights_of_one_group(
    group: dict, actions: list[dict], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        m.SceneCreate.model_validate(
            {"metadata": {"name": "Focus"}, "group": group, "actions": actions}
        )


@pytest.mark.parametrize(
    ("metadata", "group", "message"),
    [
        ({}, ROOM, "needs a name"),
        ({"name": "Day"}, DEVICE, "belongs to a room or zone"),
    ],
)
def test_a_smart_scene_is_named_and_belongs_to_a_group(
    metadata: dict, group: dict, message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        m.SmartSceneCreate.model_validate(
            {"metadata": metadata, "group": group, "week_timeslots": []}
        )


@pytest.mark.parametrize(
    "values",
    [
        pytest.param({"kind": "time"}, id="clock-without-time"),
        pytest.param(
            {"kind": "sunset", "time": {"hour": 7, "minute": 0}}, id="sunset-with-time"
        ),
        pytest.param(
            {"kind": "time", "time": {"hour": 24, "minute": 0}}, id="hour-out-of-range"
        ),
    ],
)
def test_smart_scene_times_validate_clock_and_sunset_variants(values: dict) -> None:
    with pytest.raises(ValidationError):
        m.SmartSceneStartTime.model_validate(values)


def test_palette_matches_bridge_shapes_for_dimming_and_effects() -> None:
    palette = m.ScenePalette.model_validate(
        {
            "dimming": [{"brightness": 50}],
            "effects": [{"effect": "candle"}],
            "color": [
                {"color": {"xy": {"x": 0.5, "y": 0.4}}, "dimming": {"brightness": 60}}
            ],
        }
    )
    assert palette.dimming[0].brightness == 50
    assert palette.effects[0].effect == "candle"
    assert palette.color[0].dimming.brightness == 60
