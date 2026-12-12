"""Every endpoint against an independently pinned inventory of the CLIP v2 API."""

from uuid import UUID

import httpx2
import pytest
from pydantic import ValidationError

from hueify import Hue
from hueify.clip import Endpoint
from hueify.clip import models as m
from tests.clip.contract import (
    KINDS,
    OWNER_ID,
    RESOURCE_ID,
    RESOURCES,
    kinds_with,
    resource_payload,
)

# Independent of the catalog, so that a wrong registration fails here.
UPDATE_MODELS = {
    "light": m.LightUpdate,
    "grouped_light": m.LightUpdate,
    "room": m.GroupUpdate,
    "zone": m.GroupUpdate,
    "scene": m.SceneUpdate,
    "smart_scene": m.SmartSceneUpdate,
    "entertainment_configuration": m.EntertainmentConfigurationUpdate,
    "device": m.DeviceUpdate,
    "device_software_update": m.DeviceSoftwareUpdateUpdate,
    "service_group": m.ServiceGroupUpdate,
    "motion": m.MotionUpdate,
    "camera_motion": m.EnabledUpdate,
    "temperature": m.EnabledUpdate,
    "light_level": m.EnabledUpdate,
    "contact": m.EnabledUpdate,
    "convenience_area_motion": m.EnabledUpdate,
    "security_area_motion": m.EnabledUpdate,
    "motion_area_configuration": m.EnabledUpdate,
    "button": m.ButtonUpdate,
    "zigbee_connectivity": m.ZigbeeConnectivityUpdate,
    "zigbee_device_discovery": m.ZigbeeDeviceDiscoveryUpdate,
    "behavior_instance": m.BehaviorInstanceUpdate,
    "geofence_client": m.GeofenceClientUpdate,
    "homekit": m.HomekitUpdate,
    "matter": m.MatterUpdate,
}


@pytest.fixture
def endpoints(hue: Hue) -> dict:
    catalog = vars(hue.clip).values()
    return {item.kind: item for item in catalog if isinstance(item, Endpoint)}


def test_every_specified_resource_has_an_endpoint(endpoints) -> None:
    assert set(endpoints) == {*KINDS, "switch_input_configuration"}


@pytest.mark.parametrize("resource", RESOURCES, ids=KINDS)
def test_an_endpoint_offers_only_what_the_bridge_supports(
    endpoints, resource: dict
) -> None:
    endpoint = endpoints[resource["resource_type"]]

    assert hasattr(endpoint, "create") == ("POST" in resource["collection_methods"])
    assert hasattr(endpoint, "update") == ("PUT" in resource["item_methods"])
    assert hasattr(endpoint, "delete") == ("DELETE" in resource["item_methods"])


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", KINDS)
async def test_reads_return_typed_envelopes_with_unknown_fields(
    endpoints, wire, kind: str
) -> None:
    wire.send(resource_payload(kind), error="warning")
    wire.send(resource_payload(kind))

    listed = await endpoints[kind].list()
    fetched = await endpoints[kind].get(RESOURCE_ID)

    assert wire.methods == ["GET", "GET"]
    assert wire.paths == [kind, f"{kind}/{RESOURCE_ID}"]
    assert listed.errors[0].description == "warning"
    assert listed.data == fetched.data
    assert type(fetched.data[0]) is not m.HueResource
    assert fetched.data[0].type == kind
    assert fetched.data[0].new_firmware_field == {"kept": True}


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", kinds_with("PUT"))
async def test_updates_address_one_resource_and_keep_bridge_errors(
    endpoints, wire, kind: str
) -> None:
    update = UPDATE_MODELS.get(kind, m.ResourceUpdate)()
    wire.send(error="feature unavailable on this device")

    result = await endpoints[kind].update(RESOURCE_ID, update)

    assert wire.methods == ["PUT"]
    assert wire.paths == [f"{kind}/{RESOURCE_ID}"]
    assert wire.written == [{}]
    assert result.errors[0].description == "feature unavailable on this device"


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", kinds_with("DELETE"))
async def test_deletes_address_one_resource(endpoints, wire, kind: str) -> None:
    wire.send({"rid": str(RESOURCE_ID), "rtype": kind})

    result = await endpoints[kind].delete(RESOURCE_ID)

    assert wire.methods == ["DELETE"]
    assert wire.paths == [f"{kind}/{RESOURCE_ID}"]
    assert result.data[0].rid == RESOURCE_ID


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["room", "zone"])
async def test_groups_are_created_with_metadata_and_children(
    endpoints, wire, kind: str
) -> None:
    wire.send({"rid": str(RESOURCE_ID), "rtype": kind})
    metadata = m.GroupMetadata(name="Office", archetype="office")

    await endpoints[kind].create(m.GroupCreate(metadata=metadata))

    assert (wire.methods, wire.paths) == (["POST"], [kind])
    assert wire.written == [
        {"metadata": {"name": "Office", "archetype": "office"}, "children": []}
    ]


@pytest.mark.asyncio
async def test_scenes_are_created_for_a_group(hue: Hue, wire) -> None:
    wire.send({"rid": str(RESOURCE_ID), "rtype": "scene"})
    scene = m.SceneCreate(
        metadata=m.SceneMetadata(name="Focus"),
        group=m.ResourceReference(rid=OWNER_ID, rtype=m.ResourceType.ROOM),
        actions=[],
    )

    await hue.clip.scenes.create(scene)

    assert (wire.methods, wire.paths) == (["POST"], ["scene"])
    assert wire.written == [
        {
            "metadata": {"name": "Focus"},
            "group": {"rid": str(OWNER_ID), "rtype": "room"},
            "actions": [],
        }
    ]


@pytest.mark.asyncio
async def test_smart_scenes_are_created_with_their_schedule(hue: Hue, wire) -> None:
    wire.send({"rid": str(RESOURCE_ID), "rtype": "smart_scene"})
    start = m.SmartSceneStartTime(kind="time", time=m.SmartSceneTime(hour=7, minute=30))
    target = m.ResourceReference(rid=RESOURCE_ID, rtype=m.ResourceType.SCENE)
    slot = m.SmartSceneTimeslot(target=target, start_time=start)
    day = m.SmartSceneCreate(
        metadata=m.MetadataUpdate(name="Day"),
        group=m.ResourceReference(rid=OWNER_ID, rtype=m.ResourceType.ZONE),
        week_timeslots=[m.SmartSceneDay(recurrence=["monday"], timeslots=[slot])],
    )

    await hue.clip.smart_scenes.create(day)

    (body,) = wire.written
    assert body["group"] == {"rid": str(OWNER_ID), "rtype": "zone"}
    assert body["week_timeslots"] == [
        {
            "recurrence": ["monday"],
            "timeslots": [
                {
                    "target": {"rid": str(RESOURCE_ID), "rtype": "scene"},
                    "start_time": {
                        "kind": "time",
                        "time": {"hour": 7, "minute": 30, "second": 0},
                    },
                }
            ],
        }
    ]


@pytest.mark.asyncio
async def test_updates_contain_only_supplied_fields(hue: Hue, wire) -> None:
    wire.send()
    wire.send()

    await hue.clip.rooms.update(
        RESOURCE_ID, m.GroupUpdate(metadata=m.GroupMetadataUpdate(name="Office"))
    )
    await hue.clip.rooms.update(RESOURCE_ID, m.GroupUpdate(children=[]))

    assert wire.written == [{"metadata": {"name": "Office"}}, {"children": []}]


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", kinds_with("PUT"))
async def test_snapshots_and_events_cannot_be_sent_as_updates(
    endpoints, wire, kind: str
) -> None:
    payload = resource_payload(kind)
    snapshot = m.HueResource.model_validate(payload)
    (event,) = m.HueEventMessage.model_validate({"data": [payload]}).data

    with pytest.raises(TypeError, match=f"{kind}.update expects"):
        await endpoints[kind].update(RESOURCE_ID, snapshot)
    with pytest.raises(TypeError, match=f"{kind}.update expects"):
        await endpoints[kind].update(RESOURCE_ID, event)

    assert wire.requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("kind", "other"),
    [
        ("temperature", m.MotionUpdate(enabled=True)),
        ("contact", m.BehaviorInstanceUpdate(enabled=True)),
        (
            "room",
            m.GroupCreate(metadata=m.GroupMetadata(name="Office", archetype="office")),
        ),
        ("bridge", m.HueModel()),
    ],
)
async def test_an_update_needs_the_request_model_of_its_endpoint(
    endpoints, wire, kind: str, other: m.HueModel
) -> None:
    with pytest.raises(TypeError, match="update expects"):
        await endpoints[kind].update(RESOURCE_ID, other)
    assert wire.requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", kinds_with("POST"))
async def test_an_update_cannot_create_a_resource(endpoints, wire, kind: str) -> None:
    with pytest.raises(TypeError, match="create expects"):
        await endpoints[kind].create(UPDATE_MODELS[kind]())
    assert wire.requests == []


@pytest.mark.asyncio
async def test_unspecified_schemas_accept_any_field(hue: Hue, wire) -> None:
    wire.send()

    await hue.clip.bridges.update(RESOURCE_ID, m.ResourceUpdate(future_setting=True))

    assert wire.written == [{"future_setting": True}]


@pytest.mark.asyncio
async def test_a_field_added_after_construction_is_rejected(hue: Hue, wire) -> None:
    update = m.LightUpdate()
    update.brightnes = 42

    with pytest.raises(ValidationError, match="extra_forbidden") as caught:
        await hue.clip.lights.update(RESOURCE_ID, update)

    assert caught.value.errors()[0]["loc"] == ("brightnes",)
    assert wire.requests == []


@pytest.mark.asyncio
async def test_a_value_changed_after_construction_is_checked_again(
    hue: Hue, wire
) -> None:
    dimming = m.DimmingState(brightness=50)
    update = m.LightUpdate(dimming=dimming)

    dimming.brightness = 400
    with pytest.raises(ValidationError, match="less_than_equal"):
        await hue.clip.lights.update(RESOURCE_ID, update)
    assert wire.requests == []

    dimming.brightness = 42
    wire.send()
    await hue.clip.lights.update(RESOURCE_ID, update)
    assert wire.written == [{"dimming": {"brightness": 42}}]


@pytest.mark.asyncio
async def test_items_added_to_a_request_list_are_checked(hue: Hue, wire) -> None:
    group = m.GroupCreate(metadata=m.GroupMetadata(name="Office", archetype="office"))
    group.children.append({"rid": "not-a-uuid", "rtype": "device"})

    with pytest.raises(ValidationError, match="uuid_parsing") as caught:
        await hue.clip.rooms.create(group)

    assert caught.value.errors()[0]["loc"] == ("children", 0, "rid")
    assert wire.requests == []


@pytest.mark.asyncio
async def test_an_id_cannot_leave_its_endpoint(hue: Hue, wire) -> None:
    wire.send()

    await hue.clip.lights.get("../room/1")

    assert wire.requests[0].url.raw_path.endswith(b"/light/..%2Froom%2F1")


@pytest.mark.asyncio
async def test_http_failures_are_not_translated(hue: Hue, wire) -> None:
    wire.replies.append(httpx2.Response(401))

    with pytest.raises(httpx2.HTTPStatusError):
        await hue.clip.motions.list()


@pytest.mark.asyncio
async def test_light_reads_accept_effect_capabilities_without_an_effect(
    hue: Hue, wire
) -> None:
    action = {"effect_values": ["no_effect", "candle"]}
    wire.send({**resource_payload("light"), "effects_v2": {"action": action}})

    (light,) = (await hue.clip.lights.list()).data

    assert light.effects_v2 is not None
    assert light.effects_v2.action is not None
    assert light.effects_v2.action.effect is None
    assert light.effects_v2.action.effect_values == ["no_effect", "candle"]


@pytest.mark.asyncio
async def test_scene_reads_keep_unknown_fields_in_nested_requests(
    hue: Hue, wire
) -> None:
    action = {"on": {"on": True, "future_on": 1}, "future_action": 2}
    target = {"rid": str(RESOURCE_ID), "rtype": "light"}
    wire.send(
        {
            **resource_payload("scene"),
            "metadata": {"name": "Focus", "future_metadata": 3},
            "actions": [{"target": target, "action": action}],
        }
    )

    (scene,) = (await hue.clip.scenes.get(RESOURCE_ID)).data

    assert scene.actions[0].action.model_dump(exclude_none=True) == action
    assert scene.metadata.model_extra == {"future_metadata": 3}


@pytest.mark.asyncio
async def test_behavior_instances_accept_flat_and_nested_dependees(
    hue: Hue, wire
) -> None:
    flat = {"rid": str(RESOURCE_ID), "rtype": "room"}
    target = {"rid": str(OWNER_ID), "rtype": "device"}
    nested = {"target": target, "level": "critical"}
    wire.send({**resource_payload("behavior_instance"), "dependees": [flat, nested]})

    (instance,) = (await hue.clip.behavior_instances.list()).data

    room, device = instance.dependees
    assert (room.rid, room.rtype) == (RESOURCE_ID, m.ResourceType.ROOM)
    assert (device.rid, device.rtype) == (OWNER_ID, m.ResourceType.DEVICE)
    assert device.level == "critical"


@pytest.mark.asyncio
async def test_ids_may_be_strings(hue: Hue, wire) -> None:
    wire.send()

    await hue.clip.lights.get(str(UUID(int=7)))

    assert wire.paths == [f"light/{UUID(int=7)}"]
