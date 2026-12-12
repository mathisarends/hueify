from uuid import UUID

import pytest

from hueify import Color, GroupState, Hue, UnsupportedCapabilityError

GROUPED_LIGHT_ID = UUID(int=4)


def grouped_light(**state: object) -> dict:
    return {"id": str(GROUPED_LIGHT_ID), "type": "grouped_light", **state}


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
