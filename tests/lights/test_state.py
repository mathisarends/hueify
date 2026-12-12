import pytest

from hueify import Color, LightCapabilities, LightState
from hueify.clip.models import Light


def test_a_snapshot_holds_plain_values(lamp) -> None:
    light = Light.model_validate(lamp)

    assert LightState.from_light(light, reachable=True) == LightState(
        id=light.id,
        name="Desk",
        is_on=True,
        brightness=35,
        color=Color.from_mirek(370),
        reachable=True,
        capabilities=LightCapabilities(
            supports_brightness=True,
            supports_color=False,
            supports_temperature=True,
            supports_effects=False,
            supports_gradient=False,
        ),
    )


@pytest.mark.parametrize(
    ("temperature", "expected"),
    [
        ({"mirek": 370, "mirek_valid": True}, Color.from_mirek(370)),
        ({"mirek": 370}, Color.from_mirek(370)),
        ({"mirek": 370, "mirek_valid": False}, Color.from_xy(0.5, 0.4)),
        ({"mirek": None, "mirek_valid": False}, Color.from_xy(0.5, 0.4)),
    ],
)
def test_white_light_wins_over_the_coordinate_while_it_is_valid(
    lamp, temperature: dict, expected: Color
) -> None:
    light = Light.model_validate(
        {
            **lamp,
            "color": {"xy": {"x": 0.5, "y": 0.4}},
            "color_temperature": temperature,
        }
    )

    assert LightState.from_light(light).color == expected


def test_a_plain_switch_has_neither_brightness_nor_color(lamp) -> None:
    del lamp["dimming"], lamp["color_temperature"]

    state = LightState.from_light(Light.model_validate(lamp))

    assert state.brightness is None
    assert state.color is None
    assert not state.capabilities.supports_brightness
