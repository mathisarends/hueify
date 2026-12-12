from uuid import UUID

import pytest
from pydantic import ValidationError

from hueify.clip import models as m

RESOURCE_ID = UUID(int=1)


def test_effect_action_writes_still_require_an_effect() -> None:
    with pytest.raises(ValidationError) as caught:
        m.EffectsV2Update.model_validate({"action": {"effect_values": ["candle"]}})

    assert any(
        error["loc"] == ("action", "effect") and error["type"] == "missing"
        for error in caught.value.errors()
    )


def test_effect_action_state_accepts_an_existing_action_model() -> None:
    action = m.EffectAction(effect="candle", firmware_field="retained")

    state = m.EffectsV2State.model_validate({"action": action})

    assert state.model_dump(exclude_unset=True) == {
        "action": {"effect": "candle", "firmware_field": "retained"}
    }


@pytest.mark.parametrize("points", [None, []])
def test_gradient_events_distinguish_missing_points_from_an_empty_palette(
    points: list | None,
) -> None:
    gradient = {"mode": "interpolated_palette"}
    if points is not None:
        gradient["points"] = points
    event = m.LightEvent(id=RESOURCE_ID, gradient=gradient)

    assert event.gradient.points == points
    assert event.gradient.model_dump(exclude_unset=True) == gradient
