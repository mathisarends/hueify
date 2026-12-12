from unittest.mock import AsyncMock
from uuid import UUID

import pytest

from hueify.errors import BridgeError, ResourceNotFoundError
from hueify.http import HttpClient
from hueify.models import (
    GroupCreate,
    GroupedLight,
    GroupMetadata,
    GroupUpdate,
    HueApiResponse,
    Light,
    LightUpdate,
    ResourceIdentifier,
    ResourceType,
    Room,
    Scene,
    Zone,
)
from hueify.resources import GroupedLightNamespace, RoomNamespace, ZoneNamespace

ROOM_ID = UUID("33333333-3333-3333-3333-333333333333")
ZONE_ID = UUID("55555555-5555-5555-5555-555555555555")
GROUPED_LIGHT_ID = UUID("44444444-4444-4444-4444-444444444444")
CEILING_ID = UUID("11111111-1111-1111-1111-111111111111")
CEILING_DEVICE_ID = UUID("22222222-2222-2222-2222-222222222222")
DESK_ID = UUID("66666666-6666-6666-6666-666666666666")
DESK_DEVICE_ID = UUID("77777777-7777-7777-7777-777777777777")
SCENE_ID = UUID("88888888-8888-8888-8888-888888888888")

ROOM = {
    "id": str(ROOM_ID),
    "type": "room",
    "metadata": {"name": "Office", "archetype": "office"},
    "children": [{"rid": str(CEILING_DEVICE_ID), "rtype": "device"}],
    "services": [{"rid": str(GROUPED_LIGHT_ID), "rtype": "grouped_light"}],
}

ZONE = {
    "id": str(ZONE_ID),
    "type": "zone",
    "metadata": {"name": "Desk area", "archetype": "computer"},
    "children": [{"rid": str(DESK_ID), "rtype": "light"}],
    "services": [{"rid": str(GROUPED_LIGHT_ID), "rtype": "grouped_light"}],
}

LIGHTS = [
    {
        "id": str(CEILING_ID),
        "type": "light",
        "owner": {"rid": str(CEILING_DEVICE_ID), "rtype": "device"},
        "metadata": {"name": "Ceiling"},
        "on": {"on": True},
    },
    {
        "id": str(DESK_ID),
        "type": "light",
        "owner": {"rid": str(DESK_DEVICE_ID), "rtype": "device"},
        "metadata": {"name": "Desk"},
        "on": {"on": False},
    },
]

SCENES = [
    {
        "id": str(SCENE_ID),
        "type": "scene",
        "metadata": {"name": "Focus"},
        "group": {"rid": str(ROOM_ID), "rtype": "room"},
    },
    {
        "id": "99999999-9999-9999-9999-999999999999",
        "type": "scene",
        "metadata": {"name": "Elsewhere"},
        "group": {"rid": str(ZONE_ID), "rtype": "zone"},
    },
]

GROUPED_LIGHT = {
    "id": str(GROUPED_LIGHT_ID),
    "type": "grouped_light",
    "owner": {"rid": str(ROOM_ID), "rtype": "room"},
    "on": {"on": True},
    "dimming": {"brightness": 80.0},
}


def bridge(**overrides: object) -> AsyncMock:
    responses: dict[str, object] = {
        "room": HueApiResponse[Room].model_validate({"data": [ROOM]}),
        f"room/{ROOM_ID}": HueApiResponse[Room].model_validate({"data": [ROOM]}),
        "zone": HueApiResponse[Zone].model_validate({"data": [ZONE]}),
        f"zone/{ZONE_ID}": HueApiResponse[Zone].model_validate({"data": [ZONE]}),
        "light": HueApiResponse[Light].model_validate({"data": LIGHTS}),
        "scene": HueApiResponse[Scene].model_validate({"data": SCENES}),
        f"grouped_light/{GROUPED_LIGHT_ID}": HueApiResponse[
            GroupedLight
        ].model_validate({"data": [GROUPED_LIGHT]}),
    }
    responses.update(overrides)

    client = AsyncMock(spec=HttpClient)
    client.get.side_effect = lambda endpoint, _adapter: responses[endpoint]
    client.put.return_value = HueApiResponse[ResourceIdentifier](
        data=[
            ResourceIdentifier(rid=GROUPED_LIGHT_ID, rtype=ResourceType.GROUPED_LIGHT)
        ]
    )
    return client


@pytest.mark.asyncio
async def test_room_commands_address_the_grouped_light_service() -> None:
    client = bridge()

    await RoomNamespace(client).turn_on(ROOM_ID, brightness=70)

    endpoint, update = client.put.await_args.args
    assert endpoint == f"grouped_light/{GROUPED_LIGHT_ID}"
    assert isinstance(update, LightUpdate)
    assert update.model_dump(mode="json", exclude_none=True) == {
        "on": {"on": True},
        "dimming": {"brightness": 70.0},
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "namespace,group_id", [(RoomNamespace, ROOM_ID), (ZoneNamespace, ZONE_ID)]
)
async def test_toggle_resolves_the_service_only_once(namespace, group_id) -> None:
    client = bridge()
    await namespace(client).toggle(group_id, transition=0.5)
    assert [call.args[0] for call in client.get.await_args_list] == [
        f"{namespace(client).resource_type}/{group_id}",
        f"grouped_light/{GROUPED_LIGHT_ID}",
    ]
    assert client.put.await_count == 1
    assert client.put.await_args.args[1].model_dump(exclude_none=True) == {
        "on": {"on": False},
        "dynamics": {"duration": 500},
    }


@pytest.mark.asyncio
async def test_resolved_grouped_light_commands_need_no_further_group_queries() -> None:
    client = bridge()
    service_id = await RoomNamespace(client).grouped_light_id(ROOM_ID)
    commands = GroupedLightNamespace(client)
    await commands.turn_on(service_id)
    await commands.set_brightness(service_id, 40)
    await commands.turn_off(service_id)
    assert client.get.await_count == 1
    assert client.put.await_count == 3
    assert all(
        call.args[0] == f"grouped_light/{service_id}"
        for call in client.put.await_args_list
    )


@pytest.mark.asyncio
async def test_resolved_grouped_light_reads_always_fetch_current_state() -> None:
    client = bridge()
    commands = GroupedLightNamespace(client)
    assert await commands.is_on(GROUPED_LIGHT_ID)
    client.get.side_effect = None
    client.get.return_value = HueApiResponse[GroupedLight].model_validate(
        {"data": [{**GROUPED_LIGHT, "on": {"on": False}}]}
    )
    assert not await commands.is_on(GROUPED_LIGHT_ID)
    assert client.get.await_count == 2


@pytest.mark.asyncio
async def test_zone_commands_use_the_same_command_surface_as_rooms() -> None:
    client = bridge()

    await ZoneNamespace(client).set_hex(ZONE_ID, "#ff0000")

    endpoint, _ = client.put.await_args.args
    assert endpoint == f"grouped_light/{GROUPED_LIGHT_ID}"


@pytest.mark.asyncio
async def test_room_reports_the_on_state_of_its_grouped_light() -> None:
    assert await RoomNamespace(bridge()).is_on(ROOM_ID) is True


@pytest.mark.asyncio
async def test_room_lights_resolve_through_the_devices_a_room_contains() -> None:
    room_lights = await RoomNamespace(bridge()).lights(ROOM_ID)

    assert [light.metadata.name for light in room_lights] == ["Ceiling"]


@pytest.mark.asyncio
async def test_zone_lights_resolve_through_the_light_services_it_references() -> None:
    zone_lights = await ZoneNamespace(bridge()).lights(ZONE_ID)

    assert [light.metadata.name for light in zone_lights] == ["Desk"]


@pytest.mark.asyncio
async def test_scenes_are_listed_per_group() -> None:
    room_scenes = await RoomNamespace(bridge()).scenes(ROOM_ID)
    zone_scenes = await ZoneNamespace(bridge()).scenes(ZONE_ID)

    assert [scene.metadata.name for scene in room_scenes] == ["Focus"]
    assert [scene.metadata.name for scene in zone_scenes] == ["Elsewhere"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "namespace,group_id", [(RoomNamespace, ROOM_ID), (ZoneNamespace, ZONE_ID)]
)
@pytest.mark.parametrize(
    "endpoint,model,data", [("light", Light, LIGHTS), ("scene", Scene, SCENES)]
)
@pytest.mark.parametrize("partial", [False, True])
async def test_member_lookup_raises_on_collection_errors(
    namespace, group_id, endpoint, model, data, partial
) -> None:
    response = HueApiResponse[model].model_validate(
        {
            "errors": [{"description": "collection unavailable"}],
            "data": data if partial else [],
        }
    )
    group = namespace(bridge(**{endpoint: response}))
    lookup = group.lights if endpoint == "light" else group.scenes
    with pytest.raises(BridgeError) as caught:
        await lookup(group_id)
    assert caught.value.errors == tuple(response.errors)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "namespace,group_id", [(RoomNamespace, ROOM_ID), (ZoneNamespace, ZONE_ID)]
)
async def test_empty_member_collections_return_empty_lists(namespace, group_id) -> None:
    group = namespace(
        bridge(light=HueApiResponse[Light](), scene=HueApiResponse[Scene]())
    )
    assert await group.lights(group_id) == []
    assert await group.scenes(group_id) == []


@pytest.mark.asyncio
async def test_group_without_a_grouped_light_service_reports_a_clear_error() -> None:
    without_service = HueApiResponse[Room].model_validate(
        {"data": [{**ROOM, "services": []}]}
    )
    client = bridge(**{f"room/{ROOM_ID}": without_service})

    with pytest.raises(ResourceNotFoundError, match="no grouped light service"):
        await RoomNamespace(client).turn_off(ROOM_ID)


@pytest.mark.asyncio
async def test_groups_are_found_by_their_user_visible_name() -> None:
    room = await RoomNamespace(bridge()).find_by_name("office")

    assert room.id == ROOM_ID


@pytest.mark.asyncio
async def test_create_posts_to_the_group_collection_endpoint() -> None:
    client = bridge()
    update = GroupCreate(metadata=GroupMetadata(name="Attic", archetype="attic"))

    await RoomNamespace(client).create(update)

    endpoint, data = client.post.await_args.args
    assert endpoint == "room"
    assert data is update


@pytest.mark.asyncio
async def test_update_puts_to_the_specific_group_endpoint() -> None:
    client = bridge()
    update = GroupUpdate(metadata=GroupMetadata(name="Attic", archetype="attic"))

    await RoomNamespace(client).update(ROOM_ID, update)

    endpoint, data = client.put.await_args.args
    assert endpoint == f"room/{ROOM_ID}"
    assert data is update


@pytest.mark.asyncio
async def test_delete_removes_the_specific_group_endpoint() -> None:
    client = bridge()

    response = HueApiResponse[ResourceIdentifier](
        data=[ResourceIdentifier(rid=ROOM_ID, rtype=ResourceType.ROOM)]
    )
    client.delete.return_value = response

    assert await RoomNamespace(client).delete(ROOM_ID) is response
    client.delete.assert_awaited_once_with(f"room/{ROOM_ID}")


@pytest.mark.asyncio
async def test_grouped_light_missing_from_the_bridge_reports_a_clear_error() -> None:
    client = bridge(
        **{f"grouped_light/{GROUPED_LIGHT_ID}": HueApiResponse[GroupedLight]()}
    )

    with pytest.raises(ResourceNotFoundError, match="No grouped light with ID"):
        await RoomNamespace(client).grouped_light(ROOM_ID)
