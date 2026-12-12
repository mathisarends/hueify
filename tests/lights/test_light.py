from collections.abc import Awaitable, Callable
from uuid import UUID

import pytest

from hueify import Color, Hue, Light

type Command = Callable[[Light], Awaitable[None]]

ORANGE = Color.from_xy(0.5, 0.4)
BLUE = Color.from_xy(0.2, 0.3)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("command", "payload"),
    [
        (
            lambda light: light.effect("cosmos", speed=0),
            {
                "on": {"on": True},
                "effects_v2": {
                    "action": {"effect": "cosmos", "parameters": {"speed": 0}}
                },
            },
        ),
        (
            lambda light: light.effect("candle", color=Color.from_kelvin(2700)),
            {
                "on": {"on": True},
                "effects_v2": {
                    "action": {
                        "effect": "candle",
                        "parameters": {"color_temperature": {"mirek": 370}},
                    }
                },
            },
        ),
        (
            lambda light: light.stop_effect(),
            {"effects_v2": {"action": {"effect": "no_effect"}}},
        ),
        (
            lambda light: light.timed_effect("sunrise", duration=30),
            {
                "on": {"on": True},
                "timed_effects": {"effect": "sunrise", "duration": 30000},
            },
        ),
        (
            lambda light: light.stop_timed_effect(),
            {"timed_effects": {"effect": "no_effect"}},
        ),
        (
            lambda light: light.gradient([ORANGE, BLUE], mode="interpolated_palette"),
            {
                "on": {"on": True},
                "gradient": {
                    "mode": "interpolated_palette",
                    "points": [
                        {"color": {"xy": {"x": 0.5, "y": 0.4}}},
                        {"color": {"xy": {"x": 0.2, "y": 0.3}}},
                    ],
                },
            },
        ),
        (
            lambda light: light.set_powerup("last_on_state"),
            {"powerup": {"preset": "last_on_state"}},
        ),
    ],
)
async def test_commands_send_exact_bridge_payloads(
    hue: Hue, wire, command: Command, payload: dict
) -> None:
    light = hue.lights.by_id(UUID(int=1))
    wire.send()

    await command(light)

    assert wire.methods == ["PUT"]
    assert wire.paths == [f"light/{light.id}"]
    assert wire.written == [payload]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "command",
    [
        lambda light: light.effect("candle", speed=1.1),
        lambda light: light.timed_effect("sunrise", duration=-1),
        lambda light: light.timed_effect("sunrise", duration=21601),
        lambda light: light.gradient([ORANGE]),
        lambda light: light.gradient([ORANGE] * 6),
        lambda light: light.set_powerup("custom"),
    ],
)
async def test_invalid_commands_fail_before_network_io(
    hue: Hue, wire, command: Command
) -> None:
    with pytest.raises(ValueError):
        await command(hue.lights.by_id(UUID(int=1)))
    assert wire.requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "reachable"),
    [
        ("connected", True),
        ("disconnected", False),
        ("connectivity_issue", False),
        ("unidirectional_incoming", None),
    ],
)
async def test_reachability_comes_from_the_device(
    hue: Hue, wire, lamp, status: str, reachable: bool | None
) -> None:
    connection = {
        "id": str(UUID(int=9)),
        "type": "zigbee_connectivity",
        "owner": lamp["owner"],
        "status": status,
    }
    other = {**connection, "owner": {"rid": str(UUID(int=7)), "rtype": "device"}}
    wire.send(lamp)
    wire.send(other, connection)

    state = await hue.lights.by_id(lamp["id"]).read(include_reachability=True)

    assert state.reachable is reachable
    assert wire.paths == [f"light/{lamp['id']}", "zigbee_connectivity"]


@pytest.mark.asyncio
async def test_a_light_without_a_connection_has_unknown_reachability(
    hue: Hue, wire, lamp
) -> None:
    wire.send(lamp)
    wire.send()
    state = await hue.lights.by_id(lamp["id"]).read(include_reachability=True)
    assert state.reachable is None


@pytest.mark.asyncio
async def test_a_plain_read_costs_one_request(hue: Hue, wire, lamp) -> None:
    desk = hue.lights.by_id(lamp["id"])
    wire.send(lamp)
    assert (await desk.read()).reachable is None
    wire.send(lamp)
    assert (await desk.capabilities()).supports_temperature
    assert wire.paths == [f"light/{desk.id}"] * 2
