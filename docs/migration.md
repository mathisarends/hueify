# Migration guide

## From `v0.11.0` to the next release

`Hue` replaces `Hueify`. There is no compatibility layer, so plan to update all call sites
at once. The constructor takes the same arguments; only `reconnect` is now keyword-only.

The idea behind the new client: you look a resource up once and call its commands, instead of
passing an ID to a namespace. Commands raise if the bridge reports an error, instead of
returning a response you have to check.

```python
# Before
async with Hueify() as hue:
    light = await hue.lights.find_by_name("Desk")
    response = await hue.lights.turn_on(light.id, brightness=60, transition=2)
    if response.errors:
        ...

# After
async with Hue() as hue:
    desk = await hue.lights.by_name("Desk")
    await desk.on(brightness=60, fade=2)
```

### Find and read

| Before | After |
| --- | --- |
| `(await hue.lights.list()).data` | `await hue.lights.read_all()` for states, `await hue.lights.list()` for handles |
| `await hue.lights.find_by_name("Desk")` | `await hue.lights.by_name("Desk")` |
| `await hue.lights.get_one(id)` | `await hue.lights.by_id(id).read()` |
| `await hue.lights.is_on(id)` | `(await desk.read()).is_on` |
| `await hue.rooms.lights(id)`, `await hue.rooms.scenes(id)` | `await room.lights.list()`, `await room.scenes.list()` |
| `await hue.rooms.grouped_light(id)` | `await room.read()` |
| `await hue.scenes.find_by_name("Focus", group_id=id)` | `await room.scenes.by_name("Focus")` |

- **Names must match exactly**, apart from case and surrounding spaces. Similar names are no
  longer accepted. An unknown name raises `ResourceNotFoundError` and lists the known ones.
- `read()` on lights, rooms and zones returns a `LightState` or `GroupState` with plain values.
  Everything else still returns the model of the bridge.
- Handles raise `HueifyError` subclasses for HTTP failures too, such as `AuthenticationError`
  and `BridgeConnectionError`. The `httpx2` exception is in `error.__cause__`.

### Lights, rooms and zones

| Before | After |
| --- | --- |
| `turn_on(id, kelvin=2700, transition=2)` | `on(color=Color.from_kelvin(2700), fade=2)` |
| `turn_off(id, transition=2)` | `off(fade=2)` |
| `set_brightness(id, 40)` | `on(brightness=40)` |
| `set_brightness(id, 0)` | `off()` |
| `set_rgb(id, 0, 128, 255)`, `set_hex(id, "#f80")` | `on(color=(0, 128, 255))`, `on(color="#f80")` |
| `set_color_temperature(id, 2700)` | `on(color=Color.from_kelvin(2700))` |
| `set_state(id, brightness=30)` without `on` | `set(brightness=30)` |
| `brighten(id, by=15)`, `dim(id, by=15)` | `brighten(15)`, `dim(15)` |
| `warmer(id, by=30)`, `cooler(id, by=30)` | `warmer(30)`, `cooler(30)` |
| `signal(id, "on_off_color", duration=2, colors=[xy])` | `signal("on_off_color", duration=2, colors=["red"])` |
| `set_effect(id, "candle", kelvin=2700)` | `effect("candle", color=Color.from_kelvin(2700))` |
| `set_timed_effect(id, "sunrise", duration=60)` | `timed_effect("sunrise", duration=60)` |
| `set_gradient(id, [xy, xy])` | `gradient(["red", "gold"])` |
| `set_powerup_preset(id, "safety")` | `set_powerup("safety")` |
| `apply(id, LightUpdate(...))` on a light | `hue.clip.lights.update(id, LightUpdate(...))` |
| `apply(id, LightUpdate(...))` on a room or zone | `hue.clip.grouped_lights.update(grouped_light_id, LightUpdate(...))` |
| `stop_dimming(id)` | `hue.clip.lights.update(id, m.LightUpdate(dimming_delta=m.DimmingDelta(action="stop")))` |
| `stop_color_temperature(id)` | `hue.clip.lights.update(id, m.LightUpdate(color_temperature_delta=m.ColorTemperatureDelta(action="stop")))` |

In the last rows, `m` is `hueify.clip.models`.

### Scenes, devices and sensors

| Before | After |
| --- | --- |
| `hue.scenes.activate(id, transition=2)` | `hue.scenes.by_id(id).activate(fade=2)` |
| `hue.scenes.recall(id, SceneRecallRequest(recall=...))` | `hue.clip.scenes.update(id, SceneUpdate(recall=...))` |
| `hue.smart_scenes.activate(id)` | `hue.smart_scenes.by_id(id).activate()` |
| `hue.devices.rename(id, "Desk")` | `hue.devices.by_id(id).rename("Desk")` |
| `hue.motions`, `hue.temperatures`, `hue.light_levels` | `hue.motion_sensors`, `hue.temperature_sensors`, `hue.light_level_sensors` |
| `hue.motions.enable(id)` | `hue.motion_sensors.by_id(id).enable()` |

### Everything without a handle

All other namespaces moved to `hue.clip` under the same name, such as `hue.clip.contacts`.
They have `list`, `get`, `update`, `create` and `delete`, and return the response of the
bridge as before. Their shortcuts are gone. Send the request model instead:

| Before | After, with `from hueify.clip import models as m` |
| --- | --- |
| `hue.rooms.create(data)`, `hue.rooms.delete(id)` | `hue.clip.rooms.create(data)`, `hue.clip.rooms.delete(id)` |
| `hue.contacts.enable(id)` | `hue.clip.contacts.update(id, m.EnabledUpdate(enabled=True))` |
| `hue.behavior_instances.disable(id)` | `hue.clip.behavior_instances.update(id, m.BehaviorInstanceUpdate(enabled=False))` |
| `hue.devices.set_usertest(id, True)` | `hue.clip.devices.update(id, m.DeviceUpdate(usertest=m.UserTestUpdate(usertest=True)))` |
| `hue.geofence_clients.set_at_home(id, False)` | `hue.clip.geofence_clients.update(id, m.GeofenceClientUpdate(is_at_home=False))` |
| `hue.homekit.reset(id)`, `hue.matter.reset(id)` | [Update examples](clip-v2-coverage.md#examples-without-a-handle) |
| `hue.device_software_updates.install(id)` | [Update examples](clip-v2-coverage.md#examples-without-a-handle) |
| `hue.zigbee_device_discovery.search(id)` | [Update examples](clip-v2-coverage.md#examples-without-a-handle) |
| `hue.resources.list()`, `hue.resources.get(reference)` | `hue.clip.resources.list()`, `hue.clip.resources.get(reference)` |
| `hue.resources.of("light").update(id, {...})` | `hue.raw.put(f"light/{id}", {...})` |

`update()` now takes exactly the update model of its endpoint, not a subclass. Motion sensors
need `MotionUpdate` and behavior instances `BehaviorInstanceUpdate`, which no longer inherit
from `EnabledUpdate`. `SmartSceneCreate` is for creating only. See the
[list of endpoints](clip-v2-coverage.md#endpoints).

### Events

| Before | After |
| --- | --- |
| `hue.on(ResourceType.LIGHT, handler)` and `await hue.start_stream()` | `hue.lights.on_change(handler)`, which also connects |
| `hue.off(ResourceType.LIGHT, handler)` | `hue.lights.off_change(handler)` |
| `hue.on("*", handler)` | `async for event in hue.watch()` or `hue.events.on("*", handler)` |
| `hue.on(StreamEvent.RETRY, handler)` | `hue.events.on_retry(handler)` |
| `await hue.start_stream(timeout=5)`, `await hue.stop_stream()` | `await hue.events.start(timeout_seconds=5)`, `await hue.events.stop()` |
| `hue.on_connection_change(handler)` | `hue.events.on_connection_change(handler)` |
| `ReconnectPolicy(connect_timeout=10, read_timeout=90)` | `ReconnectPolicy(connect_timeout_seconds=10, read_timeout_seconds=90)` |
| `RetryEvent.delay` | `RetryEvent.delay_seconds` |

`hue.close()` ends the event stream for good. Use `hue.events.stop()` to pause it.

### Entertainment

| Before | After |
| --- | --- |
| `hue.entertainment.stream(area, rate=30)` | `area.stream(rate=30)` |
| `await hue.entertainment.is_streaming(id)` | `(await area.read()).is_streaming` |
| `hue.entertainment.start(id)`, `stop(id)` | Open and close `area.stream()` |

Get the area with `await hue.entertainment.by_name("TV")` or `by_id(id)`. Opening and closing a
stream raises `HueifyError` subclasses instead of `httpx2` exceptions.

### Colors

The conversion functions of `hueify.color` are now part of `Color`:

| Before | After |
| --- | --- |
| `to_xy(color)`, `rgb_to_xy(rgb)` | `to_color(color).xy`, `to_color(rgb).xy` |
| `hex_to_rgb("#f80")` | `to_rgb("#f80")` |
| `xy_to_rgb(xy)`, `xy_to_hex(xy)` | `Color(xy).rgb`, `Color(xy).hex` |
| `kelvin_to_mirek(2700)`, `mirek_to_kelvin(370)` | `Color.from_kelvin(2700).mirek`, `Color.from_mirek(370).kelvin` |

`rgb` and `hex` describe the color at full brightness. The `brightness` argument is gone.

### Imports

| Before | After |
| --- | --- |
| `from hueify.models import LightUpdate` | `from hueify.clip.models import LightUpdate` |
| `from hueify import LightUpdate`, `HueApiResponse`, `ResourceType` and other bridge models | `from hueify.clip.models import ...` |
| `from hueify import Light, Device, Room, Zone, Scene, SmartScene` for models | `from hueify.clip.models import ...`. At the root, these names are the handles now. |
| `from hueify import MotionEvent` and other event models | Unchanged, or `from hueify.clip.models import ...` for the less common ones |
| `from hueify import EventStream`, `ResourceId` | `from hueify.clip import EventStream, ResourceId` |
| `from hueify import Transition` | `from hueify.duration import Duration` |
| `from hueify import FrameSource` | `from hueify.entertainment import FrameSource` |
| `LightNamespace`, `RoomNamespace` and other namespaces in annotations | The collections `Lights`, `Rooms`, ... or `hueify.clip.Endpoint` |
| `hueify.http`, `hueify.sse`, `hueify.resources` | Removed |

Two low-level changes for code that builds entertainment packets itself:
`encode_frame(area, colors, sequence, space)` takes `color_space=` by keyword, and
`protocol.BLACK` is `to_stream_rgb("black")` from `hueify.entertainment`.

The sections below cover older releases. Their examples still use `Hueify`.

## From `v0.10.0` to `v0.11.0`

If you are upgrading from `0.9.0`, apply the
[changes for `0.10.0`](#from-v090-to-v0100) first. See the
[changelog](../CHANGELOG.md#0110---2026-12-05) for the full release notes.

### HTTP types, logging, and certificates

Hueify now uses [`httpx2`](https://github.com/pydantic/httpx2) and its built-in
server-sent events support. Update the imports in code that configures Hueify
or handles its HTTP errors.

- Catch `httpx2.HTTPStatusError` and transport exceptions such as
  `httpx2.ConnectError` around Hueify calls.
- Use `httpx2.Timeout` for a custom `timeout=` and `httpx2` transports for
  `transport=`, including `httpx2.MockTransport` in tests.
- Rename logging configuration for `httpx` and `httpcore.*` to `httpx2` and
  `httpcore2.*`.
- `verify_ssl=True` now uses the operating system's trust store. To keep using
  the `certifi` bundle, declare `certifi` as a dependency and pass
  `verify_ssl=ssl.create_default_context(cafile=certifi.where())`.

```python
import httpx2

from hueify import Hueify

# Before: import httpx; Hueify(timeout=httpx.Timeout(5, connect=1))
async with Hueify(timeout=httpx2.Timeout(5, connect=1)) as hue:
    try:
        lights = await hue.lights.list()
    except httpx2.HTTPStatusError as error:  # Before: httpx.HTTPStatusError
        print(error.response.status_code)
```

`httpx` and `httpx2` install side by side, so other code in the same
environment can keep using `httpx`.

### Event stream failures

The event stream now retries unexpected failures. To detect failures while the
stream is running, use `hue.events.last_error` or subscribe to
`StreamEvent.RETRY`. If your code waits for `hue.events.running` to become
`False`, set `ReconnectPolicy(max_retries=...)` to bound consecutive retries.
A rejected application key still stops the stream immediately.

A stream that stays quiet for `read_timeout` is reopened immediately without
emitting `StreamEvent.RETRY` or using the retry budget. Use
`on_connection_change` to observe those reconnects. A read timeout before the
stream opens is recorded in `hue.events.last_error` and follows the retry
policy.

## From `v0.9.0` to `v0.10.0`

This guide covers the upgrade to `0.10.0`. The repository tag `v0.9.0` declares
`0.8.1` in `pyproject.toml`, while the PyPI release reports `0.9.0`. Check the
installed version and source when planning an upgrade. See
[CHANGELOG.md](../CHANGELOG.md) for the change list.

### Breaking: CLI removal

Replace `pip install 'hueify[cli]'` with `pip install hueify`. The `hueify`
command and `hueify.cli` module have been removed. To migrate `hueify setup`,
call `setup()` from `hueify.onboarding` in Python. It prints the credentials
to copy to your environment or `.env` file.

Migrate shell commands to calls on the async `Hueify` client. For example,
replace `hueify light on Desk --brightness 60` with the following script.

```python
import asyncio

from hueify import Hueify


async def main() -> None:
    async with Hueify() as hue:
        light = await hue.lights.find_by_name("Desk")
        response = await hue.lights.turn_on(light.id, brightness=60)
        if response.errors:
            raise SystemExit("\n".join(error.description for error in response.errors))


asyncio.run(main())
```

Scripts that used CLI exit codes or output flags should handle exceptions and
format responses as needed. For JSON, use `response.model_dump_json()`.
See [setup](guides/setup.md) and the [runnable examples](../examples/).

### Breaking: create and update payloads

`rooms.create` and `zones.create` now require `GroupCreate`, while
`scenes.create` requires `SceneCreate`. Continue to use `GroupUpdate` and
`SceneUpdate` for updates. A scene create requires metadata, a room or zone
reference, and actions targeting lights; group creation requires metadata and
accepts an empty children list.

```python
from hueify.models import (
    GroupCreate, GroupMetadata, GroupMetadataUpdate, GroupUpdate,
    LightUpdate, OnState, ResourceReference, SceneActionTarget,
    SceneCreate, SceneMetadata,
)

# Previously: hue.rooms.create(GroupUpdate(metadata=..., children=...))
await hue.rooms.create(GroupCreate(
    metadata=GroupMetadata(name="Office", archetype="office"),
    children=[],
))
await hue.rooms.update(room_id, GroupUpdate(
    metadata=GroupMetadataUpdate(name="Office upstairs"),
))

# Previously: hue.scenes.create(SceneUpdate(...))
await hue.scenes.create(SceneCreate(
    metadata=SceneMetadata(name="Focus"),
    group=ResourceReference(rid=room_id, rtype="room"),
    actions=[SceneActionTarget(
        target=ResourceReference(rid=light_id, rtype="light"),
        action=LightUpdate(on=OnState(on=True)),
    )],
))
```

Typed writes now check the expected request model; `apply` and scene `recall`
also reject the wrong model type. Typed requests reject unknown fields,
including nested fields, and some values have stricter validation. Replace
snapshot/event objects and arbitrary fields with the appropriate update model.
For example, use `LightUpdate(dimming=DimmingState(brightness=50))` rather
than `LightUpdate(brightness=50)`. For fields outside the typed schema, use an
explicit raw namespace, e.g.
`await hue.resources.of("light").update(light_id, {"future_setting": None})`.
`ResourceUpdate` remains open for explicitly unspecified update schemas.
Raw requests depend on bridge support. See the
[coverage guide](clip-v2-coverage.md#endpoints) for request models.

For `LightUpdate.gradient` and `LightUpdate.signaling`, replace
`GradientState` and `SignalingState` with `GradientUpdate` and
`SignalingUpdate`. Signaling uses singular `color`, containing `ColorState`
objects. New `effects_v2` writes use `EffectsV2Update`. Alternatively, use
`hue.lights.set_gradient(...)` and `hue.lights.signal(...)`.

`ScenePalette.dimming` now contains `DimmingState` directly instead of
`DimmingPaletteEntry`; `effects` contains `EffectAction` instead of
`EffectsPaletteEntry`, and `effects_v2` uses `EffectsV2PaletteEntry`.
Update both construction and code reading these lists. Palette values must also
satisfy the new schema limits.

### Breaking: entertainment brightness and stream errors

`EntertainmentStream.set`, `set_all`, `Frame.set`, `set_all`, and
`hueify.entertainment.protocol.to_stream_rgb` now accept the brightness as a
keyword-only fraction between 0 and 1:

```python
# Before: stream.set_all("#ff8800", 0.4)
# Before: frame.set(0, "blue", brightness=0.4)
stream.set_all("#ff8800", brightness_fraction=0.4)
frame.set(0, "blue", brightness_fraction=0.4)
```

REST command `brightness` still uses percent (0–100). Stream startup now fails
when the bridge rejects activation or the DTLS handshake is not confirmed;
handle the exception instead of assuming the stream opened. `wait_closed()`
re-raises a stored sender error even after `close()`; catch it where shutdown
is awaited. A successful subsequent `open()` clears the previous error and
resets statistics.

If stopping the entertainment area fails, `close()` and context manager exit
raise the bridge or transport error. Keep the `Hueify` client open and call
`await stream.close()` again to retry releasing the area.

### Breaking: lookups and bridge errors

`get_one()` and `find_by_name()` now raise `BridgeError` when the bridge
returns API errors, including partial-success responses. Previously these
unwrapped reads could ignore errors. Catch `BridgeError` and inspect `.errors`,
or use `get()` / `list()` to inspect the envelope explicitly. Empty successful
lookups still raise `ResourceNotFoundError`.

Duplicate exact names and tied best fuzzy matches now raise
`AmbiguousResourceError` instead of selecting a resource. Persist and use IDs;
for scenes, use `await hue.scenes.find_by_name("Focus", group_id=room_id)` to
scope the lookup. Use `fuzzy=False` if only an exact name is acceptable; it
does not resolve duplicate exact names.

### Breaking: event handling

Event classes are partial read models, no longer subclasses of writable update
models. Construct an explicit request from the fields you intend to write
instead of passing an event to an update method. Sensor and service events now
have dedicated types. An unknown resource type can arrive as `HueEvent` with
its type preserved; avoid exhaustive assumptions about known types.

Events are processed in arrival order through a bounded queue; handlers for one
event finish before the next begins. On reconnect, queued handlers finish before
connected callbacks run. Do not make a queued handler wait for a connected
callback, or the two can deadlock. Stopping cancels active handlers and discards
pending events; callbacks requesting stop should return promptly. See
[Events](guides/events.md) for lifecycle and resync details.

Use `await hue.start_stream(timeout=5)` when you need to wait for the initial
SSE connection. A rejected application key raises `StreamAuthenticationError`
and stops the stream. A transient failure can leave retries running in the
background after the wait raises.

### Upgrade checklist for agents

1. Search for `GroupUpdate` / `SceneUpdate` passed to `create`, stream or
   frame `brightness`, and positional brightness arguments; migrate them above.
2. Audit typed writes, palette construction and event-to-update conversions.
3. Handle `BridgeError`, ambiguous names and stream failures;
   review event ordering and reconnect callbacks.
4. Replace `hueify` shell commands with Python API calls.
5. Run the consuming project's tests, including bridge mocks and any available
   hardware integration checks.
