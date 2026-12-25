import pytest

from hueify import Color, ColorXY
from hueify.color import NAMED_COLORS, to_color, to_rgb


def test_constructors_agree_on_the_same_color() -> None:
    red = Color.from_rgb(255, 0, 0)

    assert red == Color.from_hex("#f00") == Color.from_hex("ff0000")
    assert red == Color.from_name("Red") == to_color("red") == to_color((255, 0, 0))


@pytest.mark.parametrize("name", ["Warm White", "warm_white", " warm-white "])
def test_names_ignore_case_and_separators(name: str) -> None:
    assert to_rgb(name) == NAMED_COLORS["warm_white"]


def test_pure_red_maps_into_the_red_corner_of_the_gamut() -> None:
    red = Color.from_rgb(255, 0, 0).xy
    green = Color.from_rgb(0, 255, 0).xy

    assert (red.x, red.y) == pytest.approx((0.735, 0.265), abs=0.01)
    assert red.x > green.x
    assert red.y < green.y


def test_black_has_no_chromaticity() -> None:
    assert Color.from_rgb(0, 0, 0).xy == ColorXY(x=0.0, y=0.0)
    assert Color.from_xy(0.3, 0.0).rgb == (0, 0, 0)


def test_a_color_renders_back_to_the_screen() -> None:
    red, green, blue = Color.from_hex("#ff8800").rgb

    assert red > green > blue
    assert min(Color.from_hex("#ffffff").rgb) > 230
    assert Color.from_xy(0.735, 0.265).hex == "#ff0016"


def test_a_color_drops_the_brightness_of_its_rgb_values() -> None:
    assert Color.from_rgb(80, 0, 0) == Color.from_rgb(255, 0, 0)


def test_only_white_light_has_a_temperature() -> None:
    warm = Color.from_kelvin(2700)
    blue = Color.from_rgb(0, 0, 255)

    assert (warm.kelvin, warm.mirek) == (2700, 370)
    assert (blue.kelvin, blue.mirek) == (None, None)


@pytest.mark.parametrize(("kelvin", "mirek"), [(1000, 500), (2700, 370), (10000, 153)])
def test_temperatures_stay_in_the_range_hue_lamps_accept(
    kelvin: int, mirek: int
) -> None:
    assert Color.from_kelvin(kelvin).mirek == mirek


def test_mirek_survives_the_detour_through_kelvin() -> None:
    warm = Color.from_mirek(370)

    assert (warm.kelvin, warm.mirek) == (2703, 370)


@pytest.mark.parametrize(
    ("kelvin", "x", "y"),
    [
        (2000, 0.5267, 0.4133),
        (2700, 0.4599, 0.4106),
        (4000, 0.3805, 0.3767),
        (6500, 0.3135, 0.3236),
    ],
)
def test_white_light_lies_on_the_planckian_locus(
    kelvin: int, x: float, y: float
) -> None:
    xy = Color.from_kelvin(kelvin).xy

    assert (xy.x, xy.y) == pytest.approx((x, y), abs=0.002)


def test_warm_white_looks_warmer_than_cool_white() -> None:
    warm_red, _, warm_blue = Color.from_kelvin(2200).rgb
    _, _, cool_blue = Color.from_kelvin(6500).rgb

    assert warm_red > warm_blue
    assert cool_blue > warm_blue


def test_every_accepted_form_resolves_to_rgb() -> None:
    assert to_rgb("#f80") == to_rgb("ff8800") == to_rgb((255, 136, 0))
    assert to_rgb(ColorXY(x=0.735, y=0.265)) == to_rgb(Color.from_xy(0.735, 0.265))


def test_typed_colors_pass_through_unchanged() -> None:
    warm = Color.from_kelvin(2700)
    xy = ColorXY(x=0.3, y=0.4)

    assert to_color(warm) is warm
    assert to_color(xy).xy is xy


@pytest.mark.parametrize(
    ("factory", "message"),
    [
        (lambda: Color.from_kelvin(0), "positive kelvin"),
        (lambda: Color(ColorXY(x=0.3, y=0.4), kelvin=0), "positive kelvin"),
        (lambda: Color.from_mirek(0), "positive mirek"),
        (lambda: Color.from_mirek(mirek=True), "positive mirek"),
        (lambda: Color.from_mirek(370.5), "positive mirek"),
        (lambda: Color.from_rgb(300, 0, 0), "Invalid RGB color"),
        (lambda: Color.from_rgb(0.5, 0, 0), "must be integers"),
        (lambda: Color.from_hex("no"), "Invalid hex color"),
        (lambda: Color.from_hex("red"), "Invalid hex color"),
        (lambda: Color.from_hex("#gggggg"), "Invalid hex color"),
        (lambda: Color.from_name("abc"), "Unknown color name"),
        (lambda: Color.from_xy(-1, 0), "greater than or equal to 0"),
        (lambda: to_rgb("chartreuse"), "Unknown color .* warm_white"),
        (lambda: to_rgb("#gggggg"), "Invalid hex color"),
        (lambda: to_rgb((255, 0, 256)), "Invalid RGB color"),
        (lambda: to_rgb((True, 0, 0)), "must be integers"),
        (lambda: to_color((0.5, 0, 0)), "must be integers"),
        (lambda: to_rgb((255, 0)), "Invalid RGB color"),
    ],
)
def test_bad_colors_report_the_offending_value(factory, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        factory()
