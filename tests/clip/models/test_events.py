from uuid import UUID

import pytest

from hueify.clip import models as m
from tests.clip.contract import KINDS

RESOURCE_ID = UUID(int=1)


@pytest.mark.parametrize("kind", [*KINDS, "switch_input_configuration"])
def test_every_resource_type_has_a_typed_partial_event(kind: str) -> None:
    payload = {"id": str(RESOURCE_ID), "type": kind, "future_change": 1}
    event = m.HueEventMessage.model_validate({"data": [payload]}).data[0]
    assert type(event) is not m.HueEvent
    assert event.type == kind
    assert event.model_dump(mode="json", exclude_none=True) == payload


@pytest.mark.parametrize(
    ("kind", "patch"),
    [
        ("device", {"usertest": {"status": "changing"}}),
        ("motion", {"sensitivity": {"status": "changing"}}),
        ("motion", {"motion": {"motion_report": {"changed": "2026-10-04T12:00:00Z"}}}),
        ("button", {"button": {"button_report": {"updated": "2026-10-04T12:00:00Z"}}}),
        (
            "relative_rotary",
            {"relative_rotary": {"rotary_report": {"rotation": {"steps": 1}}}},
        ),
        ("smart_scene", {"active_timeslot": {"timeslot_id": 1}}),
        (
            "light",
            {
                "effects_v2": {
                    "status": {"effect": "candle", "parameters": {"speed": 0.5}}
                }
            },
        ),
        ("light", {"gradient": {"points_capable": 3}}),
        ("light", {"powerup": {"configured": True}}),
        ("light", {"signaling": {"signal_values": ["on_off"]}}),
        ("light", {"dimming": {"min_dim_level": 0.2}}),
        ("grouped_light", {"dimming": {"min_dim_level": 0.2}}),
    ],
)
def test_nested_partial_events_do_not_require_snapshot_fields(
    kind: str, patch: dict
) -> None:
    event = m.HueEventMessage.model_validate(
        {"data": [{"id": str(RESOURCE_ID), "type": kind, **patch}]}
    ).data[0]
    assert type(event) is not m.HueEvent
    assert set(patch) <= event.model_fields_set
