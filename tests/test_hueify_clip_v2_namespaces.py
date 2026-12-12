"""HTTP contract tests against an independently pinned endpoint inventory."""

import json
from pathlib import Path
from uuid import UUID

import httpx2
import pytest
from pydantic import TypeAdapter, ValidationError

from hueify import AmbiguousResourceError, BridgeError, ResourceNotFoundError
from hueify.clip import models as m

RESOURCE_ID = UUID("00000000-0000-0000-0000-000000000001")
OWNER_ID = UUID("00000000-0000-0000-0000-000000000002")
CONTRACT = json.loads(
    (Path(__file__).parent / "fixtures/clip_v2_contract.json").read_text(
        encoding="utf-8"
    )
)
RESOURCES = CONTRACT["resources"]
KINDS = [resource["resource_type"] for resource in RESOURCES]


def resource_payload(kind: str) -> dict:
    payload = {
        "id": str(RESOURCE_ID),
        "type": kind,
        "owner": {"rid": str(OWNER_ID), "rtype": "device"},
        "new_firmware_field": {"kept": True},
    }
    if kind == "light":
        payload.update(metadata={"name": "Desk"}, on={"on": True})
    elif kind in {"room", "zone"}:
        payload.update(metadata={"name": "Office", "archetype": "office"})
    elif kind in {"scene", "smart_scene"}:
        payload.update(
            metadata={"name": "Focus"}, group={"rid": str(OWNER_ID), "rtype": "room"}
        )
    elif kind == "entertainment_configuration":
        payload.update(metadata={"name": "TV"})
    return payload


def write_response(kind: str) -> dict:
    return {"data": [{"rid": str(RESOURCE_ID), "rtype": kind}], "errors": []}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("kind", "request_model"),
    [
        (
            "temperature",
            m.MotionUpdate(sensitivity=m.MotionSensitivityUpdate(sensitivity=1)),
        ),
        ("contact", m.BehaviorInstanceUpdate(configuration={"enabled": True})),
        (
            "smart_scene",
            m.SmartSceneCreate(
                metadata=m.MetadataUpdate(name="Focus"),
                group=m.ResourceReference(rid=OWNER_ID, rtype=m.ResourceType.ROOM),
                week_timeslots=[],
            ),
        ),
    ],
)
async def test_typed_endpoint_rejects_other_request_models(
    bridge, kind, request_model
) -> None:
    hue, requests, _ = bridge
    with pytest.raises(TypeError, match="update expects"):
        await hue.resources[kind].update(RESOURCE_ID, request_model)
    assert requests == []


@pytest.mark.asyncio
async def test_light_and_group_controls_accept_resource_id_keyword(bridge) -> None:
    hue, requests, responses = bridge
    room = resource_payload("room")
    room["services"] = [{"rid": str(OWNER_ID), "rtype": "grouped_light"}]
    responses.extend(
        [
            write_response("light"),
            {"data": [room]},
            {
                "data": [
                    {"id": str(OWNER_ID), "type": "grouped_light", "on": {"on": False}}
                ]
            },
            write_response("grouped_light"),
        ]
    )
    await hue.lights.update(resource_id=RESOURCE_ID, data=m.LightUpdate())
    await hue.rooms.toggle(resource_id=RESOURCE_ID)
    assert [r.method for r in requests] == ["PUT", "GET", "GET", "PUT"]
    assert json.loads(requests[-1].content) == {"on": {"on": True}}


@pytest.mark.asyncio
async def test_all_specification_resource_types_have_namespaces(bridge) -> None:
    hue, _, _ = bridge
    assert set(KINDS) <= set(hue.resources.types)


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", KINDS)
async def test_list_and_get_use_specification_paths_and_preserve_response(
    bridge, kind: str
) -> None:
    hue, requests, responses = bridge
    responses.extend([{"data": [resource_payload(kind)]}] * 2)
    namespace = hue.resources[kind]

    listed = await namespace.list()
    fetched = await namespace.get_one(RESOURCE_ID)

    assert fetched == listed.data[0]
    assert isinstance(fetched, m.HueResource)
    assert fetched.type == kind
    assert type(fetched) is not m.HueResource
    assert fetched.model_dump(mode="json")["new_firmware_field"] == {"kept": True}
    assert [(r.method, r.url.path) for r in requests] == [
        ("GET", f"/clip/v2/resource/{kind}"),
        ("GET", f"/clip/v2/resource/{kind}/{RESOURCE_ID}"),
    ]
    assert all(r.headers["hue-application-key"] == "a" * 40 for r in requests)
    assert all(r.url.scheme == "https" for r in requests)


@pytest.mark.asyncio
@pytest.mark.parametrize("resource", RESOURCES, ids=KINDS)
async def test_only_specified_operations_are_exposed_on_typed_namespaces(
    bridge, resource: dict
) -> None:
    hue, _, _ = bridge
    namespace = hue.resources[resource["resource_type"]]
    assert hasattr(namespace, "create") == ("POST" in resource["collection_methods"])
    assert hasattr(namespace, "delete") == ("DELETE" in resource["item_methods"])
    assert hasattr(namespace, "update") == ("PUT" in resource["item_methods"])


PUT_KINDS = [
    resource["resource_type"]
    for resource in RESOURCES
    if "PUT" in resource["item_methods"]
]


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", PUT_KINDS)
async def test_native_updates_use_item_paths_and_keep_bridge_errors(
    bridge, kind: str
) -> None:
    hue, requests, responses = bridge
    responses.append(
        {"data": [], "errors": [{"description": "feature unavailable on this device"}]}
    )
    namespace = hue.resources[kind]
    # Keep expected request types independent of the namespace registration.
    request_model = {
        "light": m.LightUpdate,
        "grouped_light": m.LightUpdate,
        "room": m.GroupUpdate,
        "zone": m.GroupUpdate,
        "scene": m.SceneUpdate,
        "entertainment_configuration": m.EntertainmentConfigurationUpdate,
        "smart_scene": m.SmartSceneUpdate,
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
    }.get(kind, m.ResourceUpdate)

    result = await namespace.update(RESOURCE_ID, request_model())

    assert requests[0].method == "PUT"
    assert requests[0].url.path == f"/clip/v2/resource/{kind}/{RESOURCE_ID}"
    assert json.loads(requests[0].content) == {}
    assert result.errors[0].description == "feature unavailable on this device"


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", PUT_KINDS)
async def test_snapshots_cannot_be_sent_as_native_updates(bridge, kind: str) -> None:
    hue, requests, _ = bridge
    snapshot = TypeAdapter(m.AnyHueResource).validate_python(resource_payload(kind))

    with pytest.raises(TypeError, match="update expects"):
        await hue.resources[kind].update(RESOURCE_ID, snapshot)

    assert not requests


@pytest.mark.asyncio
async def test_typed_update_rejects_an_extra_field_added_after_construction(
    bridge,
) -> None:
    hue, requests, responses = bridge
    update = m.LightUpdate()
    update.brightnes = 42

    with pytest.raises(ValidationError, match="extra_forbidden") as caught:
        await hue.lights.update(RESOURCE_ID, update)

    assert caught.value.errors()[0]["loc"] == ("brightnes",)
    assert not requests

    responses.append(write_response("light"))
    await hue.resources.of("light").update(RESOURCE_ID, update)
    assert json.loads(requests[0].content) == {"brightnes": 42}


@pytest.mark.asyncio
async def test_typed_update_revalidates_mutated_nested_values(bridge) -> None:
    hue, requests, responses = bridge
    dimming = m.DimmingState(brightness=50)
    update = m.LightUpdate(dimming=dimming)
    dimming.brightness = 400

    with pytest.raises(ValidationError, match="less_than_equal") as caught:
        await hue.lights.update(RESOURCE_ID, update)

    assert caught.value.errors()[0]["loc"] == ("dimming", "brightness")
    assert not requests

    dimming.brightness = 42
    responses.append(write_response("light"))
    await hue.lights.update(RESOURCE_ID, update)
    assert json.loads(requests[0].content) == {"dimming": {"brightness": 42}}


@pytest.mark.asyncio
async def test_typed_create_revalidates_items_added_to_a_request_list(bridge) -> None:
    hue, requests, _ = bridge
    data = m.GroupCreate(metadata=m.GroupMetadata(name="Office", archetype="office"))
    data.children.append({"rid": "not-a-uuid", "rtype": "device"})

    with pytest.raises(ValidationError, match="uuid_parsing") as caught:
        await hue.rooms.create(data)

    assert caught.value.errors()[0]["loc"] == ("children", 0, "rid")
    assert not requests


@pytest.mark.asyncio
async def test_unspecified_update_schemas_require_an_explicit_request(bridge) -> None:
    hue, requests, responses = bridge
    with pytest.raises(TypeError, match="ResourceUpdate"):
        await hue.bridges.update(RESOURCE_ID, m.HueModel(future_setting=True))
    assert not requests

    responses.append(write_response("bridge"))
    await hue.bridges.update(RESOURCE_ID, m.ResourceUpdate(future_setting=True))

    assert json.loads(requests[0].content) == {"future_setting": True}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "kind",
    [
        resource["resource_type"]
        for resource in RESOURCES
        if "DELETE" in resource["item_methods"]
    ],
)
async def test_deletes_use_specification_paths(bridge, kind: str) -> None:
    hue, requests, responses = bridge
    responses.append(write_response(kind))
    result = await hue.resources[kind].delete(RESOURCE_ID)
    assert requests[0].method == "DELETE"
    assert requests[0].url.path == f"/clip/v2/resource/{kind}/{RESOURCE_ID}"
    assert result.data[0].rid == RESOURCE_ID


@pytest.mark.asyncio
async def test_light_reads_keep_effect_action_capabilities_without_an_effect(
    bridge,
) -> None:
    hue, _, responses = bridge
    action = {"effect_values": ["no_effect", "candle"]}
    light = {**resource_payload("light"), "effects_v2": {"action": action}}
    responses.extend([{"data": [light]}, {"data": [resource_payload("room"), light]}])

    (listed,) = (await hue.lights.list()).data
    _, from_inventory = (await hue.resources.list()).data
    assert isinstance(from_inventory, m.Light)
    assert from_inventory.effects_v2 == listed.effects_v2
    assert listed.effects_v2 is not None
    assert listed.effects_v2.action is not None
    assert listed.effects_v2.action.effect is None
    assert listed.effects_v2.action.effect_values == ["no_effect", "candle"]


def test_effect_action_writes_still_require_an_effect() -> None:
    with pytest.raises(ValidationError) as caught:
        m.EffectsV2Update.model_validate({"action": {"effect_values": ["candle"]}})

    assert any(
        error["loc"] == ("action", "effect") and error["type"] == "missing"
        for error in caught.value.errors()
    )


def test_effect_action_state_accepts_an_existing_action_model() -> None:
    action = m.EffectAction(effect="candle", firmware_field="retained")

    state = m.EffectsV2State.model_validate({"action": action})

    assert state.model_dump(exclude_unset=True) == {
        "action": {"effect": "candle", "firmware_field": "retained"}
    }


@pytest.mark.asyncio
async def test_collection_discovery_parses_mixed_and_future_resources(bridge) -> None:
    hue, requests, responses = bridge
    kinds = [*KINDS, "future_sensor"]
    responses.append({"data": [resource_payload(kind) for kind in kinds]})
    result = await hue.resources.list()
    assert requests[0].url.path == "/clip/v2/resource"
    assert [resource.type for resource in result.data] == kinds
    assert all(type(resource) is not m.HueResource for resource in result.data[:-1])
    assert type(result.data[-1]) is m.HueResource
    assert result.model_dump(mode="json")["data"][-1]["new_firmware_field"] == {
        "kept": True
    }


@pytest.mark.asyncio
async def test_behavior_instance_reads_accept_flat_and_nested_dependees(bridge) -> None:
    hue, _, responses = bridge
    flat = {"rid": str(RESOURCE_ID), "rtype": "room"}
    target = {"rid": str(OWNER_ID), "rtype": "device"}
    payload = {
        **resource_payload("behavior_instance"),
        "dependees": [flat, {"target": target, "level": "critical"}],
    }
    responses.extend(
        [
            {"data": [payload]},
            {"data": [resource_payload("light"), payload]},
        ]
    )

    (listed,) = (await hue.behavior_instances.list()).data
    _, from_inventory = (await hue.resources.list()).data
    assert isinstance(from_inventory, m.BehaviorInstance)
    assert from_inventory.dependees == listed.dependees
    flat_dependee, nested_dependee = listed.dependees
    assert flat_dependee.model_dump(mode="json", exclude_none=True) == flat
    assert nested_dependee.rid == OWNER_ID
    assert nested_dependee.rtype is m.ResourceType.DEVICE
    assert nested_dependee.level == "critical"
    assert nested_dependee.target == m.ResourceReference.model_validate(target)


@pytest.mark.asyncio
async def test_resource_references_resolve_through_their_namespace(bridge) -> None:
    hue, requests, responses = bridge
    responses.append({"data": [resource_payload("motion")]})
    result = await hue.resources.get_one(
        m.ResourceReference(rid=RESOURCE_ID, rtype="motion")
    )
    assert isinstance(result, m.Motion)
    assert requests[0].url.path.endswith(f"/motion/{RESOURCE_ID}")


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["motion", "future_sensor"])
async def test_registry_get_keeps_the_response_envelope(bridge, kind) -> None:
    hue, requests, responses = bridge
    payload = {"data": [resource_payload(kind)], "errors": [{"description": "warning"}]}
    responses.append(payload)

    result = await hue.resources.get(m.ResourceReference(rid=RESOURCE_ID, rtype=kind))

    assert result.data[0].type == kind
    assert result.errors[0].description == "warning"
    assert requests[0].url.path.endswith(f"/{kind}/{RESOURCE_ID}")


@pytest.mark.asyncio
@pytest.mark.parametrize("partial_success", [False, True])
@pytest.mark.parametrize(
    "operation", ["get_one", "find_by_name", "scoped_scene", "reference"]
)
async def test_unwrapped_reads_raise_with_all_bridge_errors(
    bridge, operation, partial_success
) -> None:
    hue, _, responses = bridge
    kind = "scene" if operation == "scoped_scene" else "light"
    errors = [
        {"description": "backend unavailable", "code": "backend"},
        {"description": "try again later"},
    ]
    responses.append(
        {"data": [resource_payload(kind)] if partial_success else [], "errors": errors}
    )

    with pytest.raises(
        BridgeError, match="backend unavailable; try again later"
    ) as caught:
        if operation == "reference":
            await hue.resources.get_one(
                m.ResourceReference(rid=RESOURCE_ID, rtype=kind)
            )
        elif operation == "scoped_scene":
            await hue.scenes.find_by_name("Focus", group_id=OWNER_ID)
        elif operation == "find_by_name":
            await hue.lights.find_by_name("Desk")
        else:
            await hue.lights.get_one(RESOURCE_ID)

    assert [error.model_dump() for error in caught.value.errors] == errors


@pytest.mark.asyncio
async def test_raw_requests_preserve_explicit_null_and_future_fields(bridge) -> None:
    hue, requests, responses = bridge
    responses.append(write_response("future_sensor"))
    result = await hue.resources.of("future_sensor").update(
        RESOURCE_ID, {"configuration": None, "future_setting": False}
    )
    assert json.loads(requests[0].content) == {
        "configuration": None,
        "future_setting": False,
    }
    assert result.data[0].rtype == "future_sensor"


@pytest.mark.asyncio
async def test_raw_creation_and_deletion_keep_native_responses(bridge) -> None:
    hue, requests, responses = bridge
    responses.extend([write_response("future_sensor")] * 2)
    raw = hue.resources.of("future_sensor")
    result = await raw.create({"configuration": {"setting": None}})
    await raw.delete(result.data[0].rid)
    assert [(r.method, r.url.path) for r in requests] == [
        ("POST", "/clip/v2/resource/future_sensor"),
        ("DELETE", f"/clip/v2/resource/future_sensor/{RESOURCE_ID}"),
    ]
    assert json.loads(requests[0].content) == {"configuration": {"setting": None}}


@pytest.mark.asyncio
async def test_raw_firmware_resources_can_be_found_by_metadata_name(bridge) -> None:
    hue, _, responses = bridge
    responses.append(
        {"data": [{**resource_payload("future_sensor"), "metadata": {"name": "Desk"}}]}
    )
    assert (
        await hue.resources.of("future_sensor").find_by_name("desk")
    ).id == RESOURCE_ID


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "kind", ["../light", "light/id", "light?x=1", "https://example.org", "", "light#id"]
)
async def test_raw_resource_types_cannot_escape_the_resource_path(
    bridge, kind: str
) -> None:
    hue, requests, _ = bridge
    with pytest.raises(ValueError):
        hue.resources.of(kind)
    assert not requests


@pytest.mark.asyncio
async def test_unnamed_services_are_skipped_during_name_lookup(bridge) -> None:
    hue, _, responses = bridge
    responses.append({"data": [resource_payload("button")]})
    with pytest.raises(ResourceNotFoundError, match="Known names: none"):
        await hue.buttons.find_by_name("Desk")


@pytest.mark.asyncio
async def test_geofence_names_are_found_without_metadata(bridge) -> None:
    hue, _, responses = bridge
    responses.append(
        {"data": [{**resource_payload("geofence_client"), "name": "My phone"}]}
    )
    assert (await hue.geofence_clients.find_by_name(" my PHONE ")).id == RESOURCE_ID


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["device", "geofence_client", "future_sensor"])
@pytest.mark.parametrize(
    "query, names", [("DESK", ["Desk", " desk "]), ("Des", ["Desk", "Desi"])]
)
async def test_named_services_and_raw_resources_reject_ambiguous_names(
    bridge, kind: str, query: str, names: list[str]
) -> None:
    hue, _, responses = bridge
    ids = [RESOURCE_ID, OWNER_ID]
    resources = []
    for resource_id, name in zip(ids, names, strict=True):
        payload = {**resource_payload(kind), "id": str(resource_id)}
        payload.update(
            {"name": name}
            if kind == "geofence_client"
            else {"metadata": {"name": name}}
        )
        resources.append(payload)
    responses.append({"data": resources})

    with pytest.raises(AmbiguousResourceError) as caught:
        await hue.resources[kind].find_by_name(query)

    assert all(str(resource_id) in str(caught.value) for resource_id in ids)


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["device", "geofence_client", "future_sensor"])
async def test_exact_only_lookup_also_applies_to_services_and_raw_resources(
    bridge, kind: str
) -> None:
    hue, _, responses = bridge
    payload = resource_payload(kind)
    payload.update(
        {"name": "Desk"}
        if kind == "geofence_client"
        else {"metadata": {"name": "Desk"}}
    )
    responses.extend([{"data": [payload]}] * 2)

    with pytest.raises(ResourceNotFoundError):
        await hue.resources[kind].find_by_name("Des", fuzzy=False)
    found = await hue.resources[kind].find_by_name(" DESK ", fuzzy=False)

    assert found.id == RESOURCE_ID


@pytest.mark.asyncio
async def test_empty_reads_raise_resource_not_found(bridge) -> None:
    hue, _, responses = bridge
    responses.append({"data": []})
    with pytest.raises(ResourceNotFoundError):
        await hue.motions.get_one(RESOURCE_ID)


@pytest.mark.asyncio
async def test_http_failures_are_not_hidden(bridge) -> None:
    hue, _, responses = bridge
    responses.append(401)
    with pytest.raises(httpx2.HTTPStatusError):
        await hue.motions.list()


def test_scene_creation_requires_its_group_and_actions() -> None:
    with pytest.raises(ValidationError):
        m.SceneCreate(metadata=m.SceneMetadata(name="Focus"))


@pytest.mark.parametrize(
    "model, values",
    [
        (m.EnabledUpdate, {"enabled": False}),
        (m.MotionUpdate, {"sensitivity": {"sensitivity": 0}}),
        (m.DeviceUpdate, {"metadata": {"name": "Renamed"}}),
        (m.GroupUpdate, {"metadata": {"name": "Renamed"}}),
        (m.ServiceGroupUpdate, {"services": []}),
        (m.BehaviorInstanceUpdate, {"configuration": {}, "enabled": False}),
    ],
)
def test_partial_updates_do_not_add_state_or_clear_unrelated_fields(
    model: type[m.HueModel], values: dict
) -> None:
    assert (
        model.model_validate(values).model_dump(mode="json", exclude_none=True)
        == values
    )
    with pytest.raises(ValidationError) as caught:
        model.model_validate({**values, "misspelled_setting": True})
    assert any(
        error["type"] == "extra_forbidden" and error["loc"] == ("misspelled_setting",)
        for error in caught.value.errors()
    )


@pytest.mark.parametrize(
    ("model", "payload", "location"),
    [
        (m.LightUpdate, {"brightness": 50}, ("brightness",)),
        (
            m.LightUpdate,
            {"dimming": {"brightness": 50, "brightnes": 40}},
            ("dimming", "brightnes"),
        ),
        (
            m.DeviceUpdate,
            {"metadata": {"name": "Office", "naem": "typo"}},
            ("metadata", "naem"),
        ),
        (
            m.SceneUpdate,
            {"palette": {"color": [{"color": {"xy": {"x": 0.5, "y": 0.4, "z": 0.1}}}]}},
            ("palette", "color", 0, "color", "xy", "z"),
        ),
    ],
)
def test_typed_requests_reject_misspelled_fields_at_every_schema_depth(
    model, payload, location
):
    with pytest.raises(ValidationError) as caught:
        model.model_validate(payload)

    assert any(
        error["type"] == "extra_forbidden" and error["loc"] == location
        for error in caught.value.errors()
    )


def test_typed_requests_also_check_preconstructed_nested_models():
    dimming = m.DimmingState(brightness=50, brightnes=40)
    with pytest.raises(ValidationError, match="extra_forbidden"):
        m.LightUpdate(dimming=dimming)


def test_explicitly_open_request_fields_keep_arbitrary_configuration():
    config = {"future_option": {"any_key": True}}
    request = m.BehaviorInstanceUpdate(configuration=config)
    assert request.model_dump(exclude_none=True) == {"configuration": config}


@pytest.mark.asyncio
async def test_scene_reads_keep_extensions_in_reused_request_fragments(bridge):
    hue, _, responses = bridge
    action = {"on": {"on": True, "future_on": 1}, "future_action": 2}
    payload = {
        **resource_payload("scene"),
        "metadata": {"name": "Focus", "future_metadata": 3},
        "actions": [
            {"target": {"rid": str(RESOURCE_ID), "rtype": "light"}, "action": action}
        ],
    }
    responses.append({"data": [payload]})

    result = await hue.scenes.get_one(RESOURCE_ID)

    assert result.actions[0].action.model_dump(exclude_none=True) == action
    assert result.metadata.model_extra == {"future_metadata": 3}
