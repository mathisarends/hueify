from typing import assert_type
from uuid import UUID

import pytest

from hueify import (
    AmbiguousResourceError,
    BridgeError,
    Color,
    Group,
    Groups,
    GroupState,
    Home,
    Hue,
    ResourceNotFoundError,
    Room,
    UnsupportedCapabilityError,
    Zone,
)

GROUPED_LIGHT_ID = UUID(int=4)


def grouped_light(**state: object) -> dict:
    return {"id": str(GROUPED_LIGHT_ID), "type": "grouped_light", **state}


@pytest.fixture
def downstairs() -> dict:
    return {
        "type": "zone",
        "id": str(UUID(int=5)),
        "metadata": {"name": "Downstairs", "archetype": "downstairs"},
        "services": [{"rid": str(UUID(int=6)), "rtype": "grouped_light"}],
    }


@pytest.mark.asyncio
async def test_groups_return_concrete_handles_with_their_light_services(
    hue: Hue, wire, office, downstairs
) -> None:
    wire.send(office)
    wire.send(downstairs)
    assert isinstance(hue.groups, Groups)
    groups = assert_type(await hue.groups.list(), list[Room | Zone])
    room, zone = groups
    assert isinstance(room, Group) and isinstance(room, Room)
    assert isinstance(zone, Group) and isinstance(zone, Zone)
    assert room == hue.rooms.by_id(office["id"])
    assert zone == hue.zones.by_id(downstairs["id"])
    assert (room.name, zone.name) == ("Office", "Downstairs")

    wire.send()
    await room.on()
    wire.send()
    await zone.off()
    assert wire.paths == [
        "room",
        "zone",
        f"grouped_light/{GROUPED_LIGHT_ID}",
        f"grouped_light/{UUID(int=6)}",
    ]


@pytest.mark.asyncio
async def test_group_lookup_matches_names_across_both_kinds(
    hue: Hue, wire, office, downstairs
) -> None:
    wire.send(office)
    wire.send(downstairs)
    zone = assert_type(await hue.groups.by_name(" DOWNstairs "), Room | Zone)
    assert zone == hue.zones.by_id(downstairs["id"])

    wire.send(office)
    wire.send(downstairs)
    with pytest.raises(ResourceNotFoundError, match="Known names: Office, Downstairs"):
        await hue.groups.by_name("Down")


@pytest.mark.asyncio
async def test_same_name_in_room_and_zone_reports_both_ids(
    hue: Hue, wire, office, downstairs
) -> None:
    wire.send(office)
    wire.send({**downstairs, "metadata": {"name": "office", "archetype": "office"}})
    with pytest.raises(AmbiguousResourceError) as caught:
        await hue.groups.by_name("Office")
    assert caught.value.candidates == (UUID(office["id"]), UUID(downstairs["id"]))


@pytest.mark.asyncio
async def test_group_lookup_does_not_assume_uniqueness_when_zones_fail(
    hue: Hue, wire, office
) -> None:
    wire.send(office)
    wire.send(error="unavailable")
    with pytest.raises(BridgeError, match="unavailable"):
        await hue.groups.by_name("Office")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("resource_id", "kind"), [(UUID(int=3), Room), (str(UUID(int=5)), Zone)]
)
async def test_group_id_resolves_the_correct_kind(
    hue: Hue, wire, office, downstairs, *, resource_id, kind
) -> None:
    wire.send(office)
    wire.send(downstairs)
    group = assert_type(await hue.groups.by_id(resource_id), Room | Zone)
    assert isinstance(group, kind)
    assert str(group.id) == str(resource_id)


@pytest.mark.asyncio
async def test_group_id_rejects_invalid_and_unknown_ids(hue: Hue, wire) -> None:
    with pytest.raises(ValueError):
        await hue.groups.by_id("invalid")
    assert wire.paths == []
    wire.send()
    wire.send()
    with pytest.raises(ResourceNotFoundError, match=str(UUID(int=7))):
        await hue.groups.by_id(UUID(int=7))


@pytest.mark.asyncio
async def test_reading_all_groups_shares_one_light_lookup(
    hue: Hue, wire, office, downstairs
) -> None:
    wire.send(office, {**office, "id": str(UUID(int=7)), "services": []})
    wire.send(downstairs)
    wire.send(
        {"id": str(UUID(int=6)), "type": "grouped_light", "on": {"on": True}},
        grouped_light(on={"on": False}),
    )
    assert await hue.groups.read_all() == [
        GroupState(id=UUID(office["id"]), name="Office", is_on=False),
        GroupState(id=UUID(int=7), name="Office"),
        GroupState(id=UUID(downstairs["id"]), name="Downstairs", is_on=True),
    ]
    assert wire.paths == ["room", "zone", "grouped_light"]


@pytest.mark.asyncio
async def test_a_room_from_a_lookup_knows_its_light_service(
    hue: Hue, wire, office
) -> None:
    wire.send(office)
    room = await hue.rooms.by_name("Office")
    wire.send()
    await room.on(brightness=30, fade=1)
    wire.send()
    await room.off()

    service = f"grouped_light/{GROUPED_LIGHT_ID}"
    assert wire.paths == ["room", service, service]


@pytest.mark.asyncio
async def test_a_zone_from_an_id_asks_for_its_light_service_once(
    hue: Hue, wire, office
) -> None:
    zone = hue.zones.by_id(office["id"])
    wire.send({**office, "type": "zone"})
    wire.send()
    await zone.on()
    wire.send()
    await zone.dim(10)

    service = f"grouped_light/{GROUPED_LIGHT_ID}"
    assert wire.paths == [f"zone/{zone.id}", service, service]


@pytest.mark.asyncio
async def test_reading_a_room_combines_the_group_with_its_light(
    hue: Hue, wire, office
) -> None:
    room = hue.rooms.by_id(office["id"])
    wire.send(office)
    wire.send(
        grouped_light(
            on={"on": True},
            dimming={"brightness": 40},
            color={"xy": {"x": 0.5, "y": 0.4}},
        )
    )

    assert await room.read() == GroupState(
        id=room.id,
        name="Office",
        is_on=True,
        brightness=40,
        color=Color.from_xy(0.5, 0.4),
    )
    assert wire.paths == [f"room/{room.id}", f"grouped_light/{GROUPED_LIGHT_ID}"]


@pytest.mark.asyncio
async def test_read_refreshes_the_light_service_used_by_commands(
    hue: Hue, wire, office
) -> None:
    wire.send(office)
    room = await hue.rooms.by_name("Office")
    new_id = str(UUID(int=8))
    wire.send({**office, "services": [{"rid": new_id, "rtype": "grouped_light"}]})
    wire.send({"id": new_id, "type": "grouped_light", "on": {"on": True}})
    await room.read()
    wire.send()
    await room.off()

    assert wire.paths[-2:] == [f"grouped_light/{new_id}"] * 2
    assert wire.methods[-2:] == ["GET", "PUT"]


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["room", "zone"])
async def test_reading_an_empty_group_returns_its_id_and_name(
    hue: Hue, wire, office, kind: str
) -> None:
    groups = hue.rooms if kind == "room" else hue.zones
    group = groups.by_id(office["id"])
    wire.send({**office, "type": kind, "children": [], "services": []})

    assert await group.read() == GroupState(id=group.id, name="Office")
    assert wire.paths == [f"{kind}/{group.id}"]


@pytest.mark.asyncio
async def test_reading_all_rooms_costs_two_requests(hue: Hue, wire, office) -> None:
    empty = {
        **office,
        "id": str(UUID(int=7)),
        "metadata": {"name": "Attic", "archetype": "attic"},
        "services": [],
    }
    wire.send(office, empty)
    wire.send(grouped_light(on={"on": False}))

    assert await hue.rooms.read_all() == [
        GroupState(id=UUID(office["id"]), name="Office", is_on=False),
        GroupState(id=UUID(int=7), name="Attic"),
    ]
    assert wire.paths == ["room", "grouped_light"]


@pytest.mark.asyncio
@pytest.mark.parametrize("is_on", [True, False])
async def test_toggling_a_room_reads_the_shared_light(
    hue: Hue, wire, office, is_on: bool
) -> None:
    room = hue.rooms.by_id(office["id"])
    wire.send(office)
    wire.send(grouped_light(on={"on": is_on}))
    wire.send()

    await room.toggle()

    assert wire.methods == ["GET", "GET", "PUT"]
    assert wire.written == [{"on": {"on": not is_on}}]


@pytest.mark.asyncio
async def test_a_room_without_lights_sends_no_command(hue: Hue, wire, office) -> None:
    room = hue.rooms.by_id(office["id"])
    wire.send({**office, "services": []})
    with pytest.raises(UnsupportedCapabilityError, match="Office has no lights"):
        await room.on()
    assert wire.paths == [f"room/{room.id}"]


@pytest.fixture
def bridge_home() -> dict:
    return {
        "type": "bridge_home",
        "id": str(UUID(int=9)),
        "children": [{"rid": str(UUID(int=3)), "rtype": "room"}],
        "services": [{"rid": str(GROUPED_LIGHT_ID), "rtype": "grouped_light"}],
    }


@pytest.mark.asyncio
async def test_the_home_switches_every_light_with_one_request(
    hue: Hue, wire, bridge_home
) -> None:
    home = assert_type(hue.home, Home)
    wire.send(bridge_home)
    wire.send()
    await home.off()
    wire.send()
    await home.on(brightness=40)

    service = f"grouped_light/{GROUPED_LIGHT_ID}"
    assert wire.paths == ["bridge_home", service, service]
    assert wire.methods == ["GET", "PUT", "PUT"]
    assert wire.written == [
        {"on": {"on": False}},
        {"on": {"on": True}, "dimming": {"brightness": 40}},
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("is_on", [True, False])
async def test_toggling_the_home_reads_the_shared_light(
    hue: Hue, wire, bridge_home, is_on: bool
) -> None:
    wire.send(bridge_home)
    wire.send(grouped_light(on={"on": is_on}))
    wire.send()

    await hue.home.toggle()

    assert wire.methods == ["GET", "GET", "PUT"]
    assert wire.written == [{"on": {"on": not is_on}}]


@pytest.mark.asyncio
async def test_a_home_without_lights_sends_no_command(
    hue: Hue, wire, bridge_home
) -> None:
    wire.send({**bridge_home, "services": []})
    with pytest.raises(UnsupportedCapabilityError, match="The home has no lights"):
        await hue.home.off()
    assert wire.paths == ["bridge_home"]


@pytest.mark.asyncio
async def test_a_failed_home_lookup_is_repeated_by_the_next_command(
    hue: Hue, wire, bridge_home
) -> None:
    wire.send(error="unavailable")
    with pytest.raises(BridgeError, match="unavailable"):
        await hue.home.off()

    wire.send(bridge_home)
    wire.send()
    await hue.home.off()
    assert wire.written == [{"on": {"on": False}}]
