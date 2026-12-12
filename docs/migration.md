# Migration guide

## After `v0.11.0`

### Typed Hue SDK

You can keep `Hueify()` and your existing CLIP calls. Review the
[breaking changes](../CHANGELOG.md#unreleased) first, especially if you
import models from the package root or use keyword IDs.

| Existing code | Migration |
| --- | --- |
| `from hueify import Light` for a snapshot | `from hueify.models import Light`. Also applies to Device, Room, Zone, Scene and SmartScene. |
| `lights.update(light_id=id, data=request)` | `lights.update(resource_id=id, data=request)` |
| `rooms.toggle(group_id=id)` | `rooms.toggle(resource_id=id)` |
| `scenes.update(scene_id=id, data=request)` | `scenes.update(resource_id=id, data=request)` |
| `entertainment.update(area_id=id, data=request)` | `entertainment.update(resource_id=id, data=request)` |
| `isinstance(request, EnabledUpdate)` for all enable-capable requests | Check against `hueify.models.EnabledRequest` |
| Passing a subclass to a native update | Construct the endpoint's declared [update model](clip-v2-coverage.md#namespace-inventory) directly |

#### Adopt handles incrementally

Open `Hue` once. The native client is `hue.clip`. Existing code that takes
a `Hueify` instance can receive `hue.clip` and use the same credentials,
transport and event stream. Close only the outer client.

```python
from hueify import Color, Hue

async with Hue() as hue:
    desk = await hue.lights.by_name("Desk")
    await desk.on(brightness=60, color=Color.kelvin(2700), fade=2)
    state = await desk.read()
    native = await hue.clip.lights.get_one(desk.id)
    print(state.is_on, native.on.on)
```

| Native call on `Hueify` | Handle equivalent on `Hue` |
| --- | --- |
| `(await hue.lights.list()).data` | `await hue.lights.read_all()` for snapshots or `await hue.lights.list()` for handles |
| `await hue.lights.find_by_name("Desk", fuzzy=False)` | `await hue.lights.by_name("Desk")` for a handle. Call `await desk.read()` for state. |
| `await hue.lights.get_one(id)` | `desk = hue.lights.by_id(id)`, then `await desk.read()` |
| `await hue.lights.turn_on(id, transition=2)` | `await desk.on(fade=2)` |
| `await hue.lights.set_brightness(id, 0)` | `await desk.off()`. Use `desk.on(brightness=...)` for nonzero brightness with power on. |
| `await hue.lights.set_hex(id, "#f80")` | `await desk.on(color=Color.hex("#f80"))` |
| `await hue.lights.set_state(id, brightness=30)` | `await desk.set(brightness=30)` |
| `await hue.scenes.find_by_name("Focus", group_id=room.id)` | `await room.scenes.by_name("Focus")` |
| `hue.on(ResourceType.LIGHT, handler)` and `await hue.start_stream()` | `hue.lights.on_change(handler)` in a running event loop, or `async for event in hue.lights.watch()` |
| `hue.entertainment.stream(area)` | `area.stream()` on an area found with `await hue.entertainment.by_name("TV")` |

Handle commands return `None` on acceptance. Catch `BridgeError` for CLIP
failures, including `PartialFailureError`. Keep native calls to inspect
`response.data` and `response.errors` together or to opt into fuzzy matching.
High-level `by_name()` is always exact after case folding and trimming.
See [resources](guides/resources.md) and [events](guides/events.md).

### Stream timing, colors and model imports

The numeric values keep their original units. The following updates apply to
Python callers. Bridge payloads retain the CLIP v2 keys and millisecond values.

| Before | After |
| --- | --- |
| `hue.start_stream(timeout=5)` | `hue.start_stream(timeout_seconds=5)` |
| `hue.events.start(timeout=5)` or `hue.events.wait_connected(timeout=5)` | Pass `timeout_seconds=5` to either method |
| `ReconnectPolicy(connect_timeout=10, read_timeout=90)` | `ReconnectPolicy(connect_timeout_seconds=10, read_timeout_seconds=90)` |
| `RetryEvent.delay` and its constructor keyword `delay=` | `RetryEvent.delay_seconds` and `delay_seconds=` |
| `set_rgb(id, 0, 128, 255)` on lights, rooms or zones | `set_rgb(id, red=0, green=128, blue=255)` |
| `encode_frame(area, colors, sequence, space)` | `encode_frame(area, colors, sequence, color_space=space)` |
| `from hueify.color import ColorXY` | `from hueify import ColorXY` |
| `from hueify.http.schemas import HueApiError, HueApiResponse` | `from hueify import HueApiError, HueApiResponse` |

The HTTP client setting `Hueify(timeout=...)` stays the same. Positional
stream timeouts still work. For direct use of implementation modules,
`StreamConnection.wait_connected` also takes `timeout_seconds`. Pass `port=`
to `DtlsPskConnection.connect` and `epoch=`, `sequence=` and `plaintext=`
to `RecordProtection.protect`.

### Entertainment constants

The package still exports the same constants. For direct imports from
implementation modules, use the following replacements.

| Previous import under `hueify.entertainment` | Replacement |
| --- | --- |
| `namespace.ENTERTAINMENT_CONFIGURATION_RESOURCE_TYPE` | `ResourceType.ENTERTAINMENT_CONFIGURATION` from `hueify` |
| `dtls.RECORD_HEADER_LENGTH` and `dtls.HANDSHAKE_HEADER_LENGTH` | The same names in `hueify.entertainment.records` for low-level packet inspection |
| `protocol.BLACK` | `to_stream_rgb("black")` from `hueify.entertainment` |
| `protocol.PROTOCOL_NAME` and `protocol.PROTOCOL_VERSION` | Use `hueify.entertainment.encode_frame` to write the HueStream v2 header |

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
[coverage guide](clip-v2-coverage.md#namespace-inventory) for request models.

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
