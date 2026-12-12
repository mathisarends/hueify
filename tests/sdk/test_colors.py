import pytest

from hueify import Color


def test_color_factories_agree() -> None:
    assert Color.rgb(255, 0, 0) == Color.hex("#f00") == Color.named("Red")
    assert Color.kelvin(2700).coordinates is None
    assert Color.named("warm white").mirek is None
    assert Color.xy(0.3, 0.4).value == Color.xy(0.3, 0.4).coordinates


@pytest.mark.parametrize(
    "factory",
    [
        lambda: Color.kelvin(0),
        lambda: Color.rgb(300, 0, 0),
        lambda: Color.xy(-1, 0),
        lambda: Color.hex("no"),
        lambda: Color.named("abc"),
    ],
)
def test_bad_colors_fail_during_construction(factory) -> None:
    with pytest.raises(ValueError):
        factory()
