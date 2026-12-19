# CLIP v2 coverage

`hue.clip` offers one endpoint per resource type of the bridge. Use it for everything the
[handles](guides/resources.md) don't cover: creating rooms, resetting HomeKit, reading
batteries.

```python
from hueify import Hue
from hueify.clip.models import GroupMetadataUpdate, GroupUpdate

async with Hue() as hue:
    office = await hue.rooms.by_name("Office")

    update = GroupUpdate(metadata=GroupMetadataUpdate(name="Office upstairs"))
    response = await hue.clip.rooms.update(office.id, update)
    response.raise_for_errors()
```

## What an endpoint does

| Method | Sends | Available on |
| --- | --- | --- |
| `list()` | `GET /resource/{type}` | every endpoint |
| `get(id)` | `GET /resource/{type}/{id}` | every endpoint |
| `update(id, data)` | `PUT` | every endpoint with an update model |
| `create(data)` | `POST` | rooms, zones, scenes and smart scenes |
| `delete(id)` | `DELETE` | the same four, and devices |

- Each call sends one request and returns the `HueApiResponse` of the bridge with `data`
  and `errors`. Nothing is raised for `errors` until you call `raise_for_errors()`.
- HTTP failures stay `httpx2` exceptions, such as `httpx2.HTTPStatusError`.
- `update` and `create` take exactly the model listed below. A snapshot, an event or a
  subclass is rejected before anything is sent.
- Typed requests reject unknown fields, including nested fields. The open
  `ResourceUpdate` model is the exception. Fields left at `None` are omitted.
  For an explicit JSON `null`, use [raw JSON](#raw-json).
- Responses keep fields that Hueify doesn't know. `model_dump(mode="json")` returns them.

Request and response models live in `hueify.clip.models`.

## Endpoints

| Resource type | `hue.clip.` | Response | Update | Create | Delete |
| --- | --- | --- | --- | --- | --- |
| `behavior_instance` | `behavior_instances` | `BehaviorInstance` | `BehaviorInstanceUpdate` | | |
| `behavior_script` | `behavior_scripts` | `BehaviorScript` | `ResourceUpdate` | | |
| `bell_button` | `bell_buttons` | `BellButton` | `ResourceUpdate` | | |
| `bridge` | `bridges` | `Bridge` | `ResourceUpdate` | | |
| `bridge_home` | `bridge_homes` | `BridgeHome` | read only | | |
| `button` | `buttons` | `Button` | `ButtonUpdate` | | |
| `camera_motion` | `camera_motions` | `CameraMotion` | `EnabledUpdate` | | |
| `contact` | `contacts` | `Contact` | `EnabledUpdate` | | |
| `convenience_area_motion` | `convenience_area_motions` | `ConvenienceAreaMotion` | `EnabledUpdate` | | |
| `device` | `devices` | `Device` | `DeviceUpdate` | | yes |
| `device_power` | `device_power` | `DevicePower` | read only | | |
| `device_software_update` | `device_software_updates` | `DeviceSoftwareUpdate` | `DeviceSoftwareUpdateUpdate` | | |
| `entertainment` | `entertainment_services` | `Entertainment` | `ResourceUpdate` | | |
| `entertainment_configuration` | `entertainment` | `EntertainmentConfiguration` | `EntertainmentConfigurationUpdate` | | |
| `geofence_client` | `geofence_clients` | `GeofenceClient` | `GeofenceClientUpdate` | | |
| `geolocation` | `geolocations` | `Geolocation` | `ResourceUpdate` | | |
| `grouped_light` | `grouped_lights` | `GroupedLight` | `LightUpdate` | | |
| `grouped_light_level` | `grouped_light_levels` | `GroupedLightLevel` | `ResourceUpdate` | | |
| `grouped_motion` | `grouped_motions` | `GroupedMotion` | `ResourceUpdate` | | |
| `homekit` | `homekit` | `Homekit` | `HomekitUpdate` | | |
| `light` | `lights` | `Light` | `LightUpdate` | | |
| `light_level` | `light_levels` | `LightLevel` | `EnabledUpdate` | | |
| `matter` | `matter` | `Matter` | `MatterUpdate` | | |
| `matter_fabric` | `matter_fabrics` | `MatterFabric` | `ResourceUpdate` | | |
| `motion` | `motions` | `Motion` | `MotionUpdate` | | |
| `motion_area_candidate` | `motion_area_candidates` | `MotionAreaCandidate` | `ResourceUpdate` | | |
| `motion_area_configuration` | `motion_area_configurations` | `MotionAreaConfiguration` | `EnabledUpdate` | | |
| `relative_rotary` | `relative_rotaries` | `RelativeRotary` | `ResourceUpdate` | | |
| `room` | `rooms` | `Room` | `GroupUpdate` | `GroupCreate` | yes |
| `scene` | `scenes` | `Scene` | `SceneUpdate` | `SceneCreate` | yes |
| `security_area_motion` | `security_area_motions` | `SecurityAreaMotion` | `EnabledUpdate` | | |
| `service_group` | `service_groups` | `ServiceGroup` | `ServiceGroupUpdate` | | |
| `smart_scene` | `smart_scenes` | `SmartScene` | `SmartSceneUpdate` | `SmartSceneCreate` | yes |
| `speaker` | `speakers` | `Speaker` | `ResourceUpdate` | | |
| `switch_input_configuration` | `switch_input_configurations` | `SwitchInputConfiguration` | `SwitchInputConfigurationUpdate` | | |
| `tamper` | `tampers` | `Tamper` | `ResourceUpdate` | | |
| `temperature` | `temperatures` | `Temperature` | `EnabledUpdate` | | |
| `wifi_connectivity` | `wifi_connectivity` | `WifiConnectivity` | `ResourceUpdate` | | |
| `zgp_connectivity` | `zgp_connectivity` | `ZgpConnectivity` | `ResourceUpdate` | | |
| `zigbee_connectivity` | `zigbee_connectivity` | `ZigbeeConnectivity` | `ZigbeeConnectivityUpdate` | | |
| `zigbee_device_discovery` | `zigbee_device_discovery` | `ZigbeeDeviceDiscovery` | `ZigbeeDeviceDiscoveryUpdate` | | |
| `zone` | `zones` | `Zone` | `GroupUpdate` | `GroupCreate` | yes |

`ResourceUpdate` means that the public specification names no field you can change. It
accepts any keyword, e.g. `ResourceUpdate(future_setting=True)`, without knowing whether the
bridge supports it.

`hue.clip.entertainment` holds the entertainment areas of the Hue app,
`hue.clip.entertainment_services` the streaming service of each device.

## Every resource at once

```python
inventory = await hue.clip.resources.list()
inventory.raise_for_errors()
for resource in inventory.data:
    print(resource.type, resource.id)

response = await hue.clip.lights.get(light_id)
response.raise_for_errors()
owner = await hue.clip.resources.get(response.data[0].owner)
owner.raise_for_errors()
```

`resources.list()` returns what the bridge really has, each in its own model.
`resources.get()` follows a reference such as `owner`, a child or a service. Types that
Hueify doesn't know arrive as `HueResource` with all their fields.

## Raw JSON

```python
await hue.raw.get("light")
await hue.raw.put(f"light/{light_id}", {"future_setting": None})
```

`hue.raw` has `get`, `post`, `put` and `delete` for any path below `/clip/v2/resource`. It
sends your dictionary unchanged and returns the JSON of the bridge as a `RawResponse`, a
dictionary with the lists `data` and `errors`.

## Examples without a handle

```python
from hueify.clip import models as m

clip = hue.clip
await clip.homekit.update(homekit_id, m.HomekitUpdate(action="homekit_reset"))
await clip.matter.update(
    matter_id, m.MatterUpdate(action=m.MatterAction(action_type="matter_reset"))
)
await clip.zigbee_device_discovery.update(
    discovery_id,
    m.ZigbeeDeviceDiscoveryUpdate(action=m.DiscoveryAction(action_type="search")),
)
await clip.device_software_updates.update(
    update_id,
    m.DeviceSoftwareUpdateUpdate(install=m.SoftwareInstall(install_state="install")),
)
await clip.behavior_instances.update(instance_id, m.BehaviorInstanceUpdate(enabled=False))
await clip.geofence_clients.update(client_id, m.GeofenceClientUpdate(is_at_home=False))
```

Model fields use milliseconds, unlike the seconds of the handles.

### Creating a smart scene

A smart scene switches existing scenes of one room or zone over the day:

```python
from hueify.clip import models as m

focus = m.SmartSceneTimeslot(
    start_time=m.SmartSceneStartTime(
        kind="time", time=m.SmartSceneTime(hour=8, minute=0)
    ),
    target=m.ResourceReference(rid=focus_scene_id, rtype="scene"),
)
relax = m.SmartSceneTimeslot(
    start_time=m.SmartSceneStartTime(kind="sunset"),
    target=m.ResourceReference(rid=relax_scene_id, rtype="scene"),
)
workday = m.SmartSceneCreate(
    metadata=m.MetadataUpdate(name="Working day"),
    group=m.ResourceReference(rid=room_id, rtype="room"),
    transition_duration=60_000,
    week_timeslots=[
        m.SmartSceneDay(
            recurrence=["monday", "tuesday", "wednesday", "thursday", "friday"],
            timeslots=[focus, relax],
        )
    ],
)
response = await hue.clip.smart_scenes.create(workday)
response.raise_for_errors()
await hue.smart_scenes.by_id(response.data[0].rid).activate()
```

## Where the inventory comes from

The endpoints follow [OpenHue API revision
1ffc817](https://github.com/openhue/openhue-api/tree/1ffc817857abf456d5ff2ae50400ef768dbce28e),
retrieved on 2026-10-04. The tests check all 41 resource types of that revision against
`tests/clip/fixtures/clip_v2_contract.json`. `switch_input_configuration` comes from the
public [Hue announcements](https://developers.meethue.com/).

OpenHue publishes its specification under Apache-2.0. Hueify is an independent
implementation under the MIT license.

This covers the public specification, not necessarily everything in the
[official reference](https://developers.meethue.com/develop/hue-api-v2/api-reference/),
which needs an account. Known gaps:

- Creating and configuring MotionAware areas, and Bridge Pro migration
- Custom power-up settings and managing entertainment areas
- Creating and deleting behavior instances, and writing the geolocation

[Raw JSON](#raw-json) reaches those too. The tests never contact a real bridge, so effects,
resets, software installs and streaming depend on your hardware.
