"""Commands that a light and a whole group share, with their exact payloads."""

from collections.abc import Awaitable, Callable
from datetime import timedelta
from uuid import UUID

import pytest

from hueify import Color, Hue, LightControl

type Command = Callable[[LightControl], Awaitable[None]]

ORANGE = Color.from_xy(0.5, 0.4)
BLUE = Color.from_xy(0.2, 0.3)

COMMANDS: list[tuple[Command, dict]] = [
    (
        lambda light: light.on(
            brightness=60, color=Color.from_kelvin(2700), fade=timedelta(seconds=0.5)
        ),
        {
            "on": {"on": True},
            "dimming": {"brightness": 60},
            "color_temperature": {"mirek": 370},
            "dynamics": {"duration": 500},
        },
    ),
    (lambda light: light.on(), {"on": {"on": True}}),
    (
        lambda light: light.set(brightness=0, fade=0),
        {"dimming": {"brightness": 0}, "dynamics": {"duration": 0}},
    ),
    (
        lambda light: light.set(color=ORANGE),
        {"color": {"xy": {"x": 0.5, "y": 0.4}}},
    ),
    (
        lambda light: light.off(fade=1.5),
        {"on": {"on": False}, "dynamics": {"duration": 1500}},
    ),
    (
        lambda light: light.brighten(15),
        {"dimming_delta": {"action": "up", "brightness_delta": 15}},
    ),
    (
        lambda light: light.dim(5),
        {"dimming_delta": {"action": "down", "brightness_delta": 5}},
    ),
    (
        lambda light: light.warmer(20),
        {"color_temperature_delta": {"action": "up", "mirek_delta": 20}},
    ),
    (
        lambda light: light.cooler(30),
        {"color_temperature_delta": {"action": "down", "mirek_delta": 30}},
    ),
    (lambda light: light.identify(), {"alert": {"action": "breathe"}}),
    (
        lambda light: light.signal("on_off", duration=2),
        {"signaling": {"signal": "on_off", "duration": 2000}},
    ),
    (
        lambda light: light.signal("alternating", duration=3, colors=[ORANGE, BLUE]),
        {
            "signaling": {
                "signal": "alternating",
                "duration": 3000,
                "color": [{"xy": {"x": 0.5, "y": 0.4}}, {"xy": {"x": 0.2, "y": 0.3}}],
            }
        },
    ),
    (
        lambda light: light.signal("no_signal"),
        {"signaling": {"signal": "no_signal"}},
    ),
]

INVALID_COMMANDS: list[tuple[Command, str]] = [
    (lambda light: light.on(brightness=101), "less than or equal to 100"),
    (lambda light: light.set(), "Provide brightness or color"),
    (lambda light: light.off(fade=-1), "cannot be negative"),
    (lambda light: light.warmer(348), "less than or equal to 347"),
    (
        lambda light: light.signal("disco", duration=1),  # ty: ignore[invalid-argument-type]
        "Unknown signal",
    ),
    (lambda light: light.signal("on_off"), "needs a duration"),
    (
        lambda light: light.signal("alternating", duration=1, colors=[ORANGE]),
        "alternating needs 2 colors",
    ),
    (
        lambda light: light.signal("on_off", duration=1, colors=[ORANGE]),
        "on_off needs 0 colors",
    ),
]


@pytest.mark.asyncio
@pytest.mark.parametrize(("command", "payload"), COMMANDS)
async def test_a_command_is_one_write_to_a_light(
    hue: Hue, wire, command: Command, payload: dict
) -> None:
    light = hue.lights.by_id(UUID(int=1))
    wire.send()

    await command(light)

    assert wire.methods == ["PUT"]
    assert wire.paths == [f"light/{light.id}"]
    assert wire.written == [payload]


@pytest.mark.asyncio
@pytest.mark.parametrize(("command", "payload"), COMMANDS)
async def test_a_group_accepts_the_same_commands(
    hue: Hue, wire, office, command: Command, payload: dict
) -> None:
    wire.send(office)
    room = await hue.rooms.by_name("Office")
    wire.send()

    await command(room)

    assert wire.methods == ["GET", "PUT"]
    assert wire.paths == ["room", f"grouped_light/{UUID(int=4)}"]
    assert wire.written == [payload]


@pytest.mark.asyncio
@pytest.mark.parametrize(("command", "message"), INVALID_COMMANDS)
async def test_an_invalid_command_never_reaches_the_bridge(
    hue: Hue, wire, command: Command, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        await command(hue.lights.by_id(UUID(int=1)))
    assert wire.requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize("is_on", [True, False])
async def test_toggle_reads_the_power_state_first(
    hue: Hue, wire, lamp, is_on: bool
) -> None:
    wire.send({**lamp, "on": {"on": is_on}})
    wire.send()

    await hue.lights.by_id(lamp["id"]).toggle()

    assert wire.methods == ["GET", "PUT"]
    assert wire.written == [{"on": {"on": not is_on}}]
