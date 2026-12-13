import json
from typing import assert_type
from uuid import UUID

import httpx2
import pytest

import hueify
from hueify import (
    Color,
    ConnectionStatus,
    GroupState,
    Hue,
    Light,
    LightState,
    MissingCredentialsError,
    MotionSensor,
    RetryEvent,
    Room,
    Scene,
    Watch,
    Zone,
)
from hueify.clip import models as m


def test_the_package_exports_every_name_it_lists() -> None:
    missing = set(hueify.__all__) - set(vars(hueify))
    assert "Hue" in hueify.__all__
    assert missing == set()


@pytest.mark.asyncio
async def test_handles_are_typed_and_share_one_session(
    hue: Hue, wire, lamp, office
) -> None:
    assert not hue.events.running
    assert hue.clip.events is hue.events
    assert hue.clip.raw is hue.raw

    wire.send(office)
    room = assert_type(await hue.rooms.by_name("Office"), Room)
    wire.send(office)
    wire.send(lamp)
    desk = assert_type(await room.lights.by_name("Desk"), Light)
    wire.send()
    await desk.on(brightness=80, color=Color.from_kelvin(4000), fade=2)
    wire.send(lamp)
    state = assert_type(await desk.read(), LightState)
    assert state.brightness == 35

    wire.send()
    await room.off(fade=5)
    assert wire.paths == [
        "room",
        f"room/{room.id}",
        "light",
        f"light/{desk.id}",
        f"light/{desk.id}",
        f"grouped_light/{UUID(int=4)}",
    ]

    assert_type(hue.zones.by_id(UUID(int=1)), Zone)
    assert_type(hue.scenes.by_id(UUID(int=1)), Scene)
    assert_type(hue.motion_sensors.by_id(UUID(int=1)), MotionSensor)
    assert_type(hue.motion_sensors.watch(), Watch[m.MotionEvent])
    assert_type(desk.watch(), Watch[m.LightEvent])
    assert_type(hue.lights.watch(), Watch[m.LightEvent])
    assert_type(room.lights.watch(), Watch[m.LightEvent])
    assert_type(room.watch(), Watch[m.RoomEvent])
    assert_type(hue.groups.watch(), Watch[m.GroupEvent])
    assert_type(hue.buttons.watch(), Watch[m.ButtonEvent])
    assert_type(
        hue.entertainment.by_id(UUID(int=1)).watch(),
        Watch[m.EntertainmentConfigurationEvent],
    )
    assert_type(hue.watch(), Watch[m.HueEvent])
    assert_type(
        hue.clip.events.watch("grouped_light", m.GroupedLightEvent),
        Watch[m.GroupedLightEvent],
    )
    assert_type(hue.events.watch_connection(), Watch[ConnectionStatus])
    assert_type(hue.events.watch_retries(), Watch[RetryEvent])

    wire.send()
    assert assert_type(await hue.lights.list(), list[Light]) == []
    wire.send()
    assert assert_type(await hue.lights.read_all(), list[LightState]) == []
    wire.send()
    wire.send()
    assert assert_type(await hue.rooms.read_all(), list[GroupState]) == []


@pytest.mark.asyncio
async def test_raw_and_typed_access_keep_the_bridge_envelope(
    hue: Hue, wire, lamp
) -> None:
    wire.send(lamp, error="partial")
    response = assert_type(await hue.clip.lights.list(), m.HueApiResponse[m.Light])
    assert isinstance(response.data[0], m.Light)
    assert response.errors[0].description == "partial"

    wire.send({"future": None})
    assert (await hue.raw.get("future"))["data"] == [{"future": None}]
    wire.send(error="unavailable")
    result = await hue.raw.put("light/desk", {"future": None})
    assert result["errors"][0]["description"] == "unavailable"
    assert json.loads(wire.requests[-1].content) == {"future": None}
    wire.send()
    await hue.raw.post("future", {"configuration": {"extra": True}})
    wire.send()
    await hue.raw.delete("future/id")
    assert wire.methods == ["GET", "GET", "PUT", "POST", "DELETE"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "path",
    [
        "../light",
        "%2e%2e/foo",
        "/light",
        "https://other.invalid",
        "light?query",
        "light//id",
        "",
    ],
)
async def test_invalid_raw_write_never_reaches_transport(
    hue: Hue, wire, path: str
) -> None:
    with pytest.raises(ValueError):
        await hue.raw.put(path, {})
    assert wire.requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize("bridge_ip", [None, "192.0.2.9"])
async def test_arguments_take_precedence_over_the_environment(
    monkeypatch, wire, bridge_ip: str | None
) -> None:
    monkeypatch.setenv("HUE_BRIDGE_IP", "192.0.2.1")
    monkeypatch.setenv("HUE_APP_KEY", "a" * 40)
    wire.send()

    transport = httpx2.MockTransport(wire.respond)
    async with Hue(bridge_ip, transport=transport) as hue:
        await hue.lights.list()

    (request,) = wire.requests
    assert request.url.host == (bridge_ip or "192.0.2.1")
    assert request.headers["hue-application-key"] == "a" * 40


def test_missing_credentials_explain_the_setup(without_stored_credentials) -> None:
    with pytest.raises(MissingCredentialsError, match=r"hueify\.onboarding\.setup\(\)"):
        Hue()
