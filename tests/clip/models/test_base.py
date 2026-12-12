import pytest
from pydantic import ValidationError

from hueify.clip import models as m


@pytest.mark.parametrize(
    "model, values",
    [
        (m.EnabledUpdate, {"enabled": False}),
        (m.MotionUpdate, {"sensitivity": {"sensitivity": 0}}),
        (m.DeviceUpdate, {"metadata": {"name": "Renamed"}}),
        (m.GroupUpdate, {"metadata": {"name": "Renamed"}}),
        (m.ServiceGroupUpdate, {"services": []}),
        (m.BehaviorInstanceUpdate, {"configuration": {}, "enabled": False}),
    ],
)
def test_partial_updates_do_not_add_state_or_clear_unrelated_fields(
    model: type[m.HueModel], values: dict
) -> None:
    assert (
        model.model_validate(values).model_dump(mode="json", exclude_none=True)
        == values
    )
    with pytest.raises(ValidationError) as caught:
        model.model_validate({**values, "misspelled_setting": True})
    assert any(
        error["type"] == "extra_forbidden" and error["loc"] == ("misspelled_setting",)
        for error in caught.value.errors()
    )


@pytest.mark.parametrize(
    ("model", "payload", "location"),
    [
        (m.LightUpdate, {"brightness": 50}, ("brightness",)),
        (
            m.LightUpdate,
            {"dimming": {"brightness": 50, "brightnes": 40}},
            ("dimming", "brightnes"),
        ),
        (
            m.DeviceUpdate,
            {"metadata": {"name": "Office", "naem": "typo"}},
            ("metadata", "naem"),
        ),
        (
            m.SceneUpdate,
            {"palette": {"color": [{"color": {"xy": {"x": 0.5, "y": 0.4, "z": 0.1}}}]}},
            ("palette", "color", 0, "color", "xy", "z"),
        ),
    ],
)
def test_typed_requests_reject_misspelled_fields_at_every_schema_depth(
    model, payload, location
):
    with pytest.raises(ValidationError) as caught:
        model.model_validate(payload)

    assert any(
        error["type"] == "extra_forbidden" and error["loc"] == location
        for error in caught.value.errors()
    )


def test_typed_requests_also_check_preconstructed_nested_models():
    dimming = m.DimmingState(brightness=50, brightnes=40)
    with pytest.raises(ValidationError, match="extra_forbidden"):
        m.LightUpdate(dimming=dimming)


def test_explicitly_open_request_fields_keep_arbitrary_configuration():
    config = {"future_option": {"any_key": True}}
    request = m.BehaviorInstanceUpdate(configuration=config)
    assert request.model_dump(exclude_none=True) == {"configuration": config}
