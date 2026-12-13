# Migration guide

## After `v0.12.0`: from callbacks to `watch()`

[`watch()`](guides/events.md) is now the one way to consume events. Callback registration
still works and raises a `DeprecationWarning`. A later breaking release will remove it.

| Deprecated | Replacement |
| --- | --- |
| `@desk.on_change`, `desk.on_change(fn)`, also on collections such as `hue.buttons` | `async for change in desk.watch(): await fn(change)` |
| `hue.events.on("*", fn)` | `async for change in hue.watch(): await fn(change)` |
| `hue.events.on("light", fn)` | `async for change in hue.lights.watch(): await fn(change)` |
| `hue.events.on("contact", fn)` and other types without a handle | [`hue.clip.events.watch("contact", m.ContactEvent)`](guides/events.md#what-an-event-contains) |
| `hue.events.on_connection_change(fn)` | `async for status in hue.events.watch_connection(): await fn(status)` |
| `hue.events.on_retry(fn)` | `async for retry in hue.events.watch_retries(): await fn(retry)` |
| `off_change`, `off`, `off_connection_change`, `off_retry` | Leave the `async with` block, call `aclose()`, or cancel and await the task that iterates |
| `EventHandler`, `ConnectionHandler`, `RetryHandler` | Annotate your function with the event type, such as `LightEvent`, `ConnectionStatus` or `RetryEvent` |

Registration started the work in the background. A loop needs a task that you own:

```python
from hueify import Hue, LightEvent


async def on_light(change: LightEvent) -> None:
    print(change.id, change.brightness)


# Previously: hue.lights.on_change(on_light)
async def follow_lights(hue: Hue) -> None:
    async for change in hue.lights.watch():
        await on_light(change)


async with Hue() as hue, asyncio.TaskGroup() as tasks:
    tasks.create_task(follow_lights(hue))
```

What else changes with the loop:

- If you registered a callback and then waited for `hue.events.start()` before a write,
  [enter the watch](guides/events.md#subscribe-before-you-trigger-a-change) instead:
  `async with desk.watch() as changes:`. It waits for the connection as well.
- An exception in a callback was logged. In a loop it ends your task, so handle it there or
  let it reach the task's owner.
- Callbacks for one event finished before the next event began. Separate watches don't wait
  for each other. This matters if you reload state on reconnect, so follow
  [this pattern](guides/events.md#reload-state-after-an-outage).
- `hue.events.on()` needed a separate `start()`. Resource watches connect on their own.
  `watch_connection()` and `watch_retries()` don't. The first one begins with the current
  status, where the callback only reported changes.

`watch()` used to return an async generator and now returns a
[`Watch`](guides/events.md#end-a-watch). `async for`, `anext()`, `aclose()` and
`contextlib.aclosing()` work as before. Replace the annotation `AsyncGenerator[LightEvent]`
with `Watch[LightEvent]` from `hueify`, or with `AsyncIterator[LightEvent]`. `asend()` and
`athrow()` are gone.

While you still use callbacks, these rules apply to them:

- All callbacks share one queue of `event_queue_size` events, counted by
  `hue.events.pending_events`. When it is full, Hueify stops reading from the bridge, which
  holds up the watches too.
- Connection callbacks run after the events from before the outage. An event callback must
  therefore never wait for a later event or for a connection callback.
- `stop()` cancels running event callbacks and gives connection callbacks five seconds to
  return. Called from a callback, it only requests the stop. `wait_connected()` returns
  `False` at once inside a disconnect callback.
- Each retry callback keeps the latest 16 retries it has yet to see. `hue.close()` cancels it.

## From `v0.11.0` to `v0.12.0`

Install with `python -m pip install "hueify>=0.12.0"`. Keep your existing keys.
Replace `Hueify` with `Hue` and pass `reconnect=` by keyword. The old client has
been removed.

```python
from hueify import Color, Hue

async with Hue() as hue:
    desk = await hue.lights.by_name("Desk")
    await desk.on(brightness=60, color=Color.from_kelvin(2700), fade=2)
    state = await desk.read()
```

[Handle commands](guides/resources.md#errors) return `None` on success.
Catch `HueifyError` for bridge and HTTP failures. `PartialFailureError` exposes
both `.errors` and `.data`. The original HTTP exception is in `__cause__`.

### Find and control resources

Names match exactly after trimming and case folding. Missing or duplicate names
raise `ResourceNotFoundError` or `AmbiguousResourceError`. To narrow a search,
use `room = await hue.rooms.by_name("Office")` and look inside that room.

| 0.11.0 | 0.12.0 |
| --- | --- |
| `await hue.lights.find_by_name("Desk")` | `await hue.lights.by_name("Desk")` or `await room.lights.by_name("Desk")` |
| `await hue.lights.get_one(id)` | `desk = hue.lights.by_id(id)`, then `await desk.read()` |
| `(await hue.lights.list()).data` | `await hue.lights.read_all()` for states, `await hue.lights.list()` for handles |
| `await hue.lights.is_on(id)` | `(await desk.read()).is_on` |
| `await hue.lights.turn_on(id, transition=2)` | `await desk.on(fade=2)` |
| `await hue.lights.set_brightness(id, 40)` | `await desk.on(brightness=40)`. For zero, use `await desk.off()` |
| `await hue.lights.set_state(id, brightness=30)` | `await desk.set(brightness=30)` leaves power unchanged |
| `await hue.lights.set_hex(id, "#f80")` | `await desk.on(color="#f80")` or pass an RGB tuple |
| `await hue.rooms.lights(id)`, `await hue.rooms.scenes(id)` | `await room.lights.list()`, `await room.scenes.list()` for handles, or `read_all()` for snapshots |
| `await hue.rooms.grouped_light(id)` | `await room.read()` for the shared state |
| `await hue.scenes.find_by_name("Focus", group_id=id)` | `await room.scenes.by_name("Focus")` or `await room.activate_scene("Focus")` to play it |
| `await hue.smart_scenes.activate(id)` | `await hue.smart_scenes.by_id(id).activate()` |
| `await hue.devices.rename(id, "Desk")` | `await hue.devices.by_id(id).rename("Desk")` |
| `hue.motions`, `hue.temperatures`, `hue.light_levels` | `hue.motion_sensors`, `hue.temperature_sensors`, `hue.light_level_sensors` |

[Light commands](guides/lights.md) take seconds or `timedelta` for `fade` and
`duration`. Drop the ID on handles. Rename `by=` to `amount=` for relative changes
and use `effect()`, `timed_effect()`, `gradient()` and `set_powerup()` on lights.
Pass integer RGB channels from 0 to 255 and positive integers for kelvin and
mirek. Convert fractional channels explicitly before calling Hueify.

### Bridge requests and imports

For the original response with `.data` and `.errors`, move `list`, `get`, `update`,
`create` and `delete` to the corresponding [CLIP endpoint](clip-v2-coverage.md#endpoints)
where supported. Call `response.raise_for_errors()`. HTTP failures still raise
`httpx2` exceptions here. Replace shortcuts such as `apply` and `recall` with
`update` and the endpoint's exact model, including `SceneUpdate(recall=...)`,
`MotionUpdate` or `BehaviorInstanceUpdate`. For a room or zone, pass the
grouped light service ID to `hue.clip.grouped_lights.update()`. Find it in
the group's `services` under `rtype == "grouped_light"`.
See [more examples](clip-v2-coverage.md#examples-without-a-handle).

```python
from hueify.clip import models as m

response = await hue.clip.lights.update(desk.id, m.LightUpdate(on=m.OnState(on=True)))
response.raise_for_errors()
# Previously hue.resources.of("light").update(...)
payload = await hue.raw.put(f"light/{desk.id}", {"future_setting": None})
```

| 0.11.0 | 0.12.0 |
| --- | --- |
| Bridge models from `hueify` or `hueify.models` | `hueify.clip.models`. Root names such as `Light` and `Room` now refer to handles |
| `hueify.http`, `hueify.resources`, `hueify.sse`, `hueify.retry` | Use `hue.clip` and `hue.raw` for requests, `hueify.clip.events` for stream types |
| `*Namespace`, `ResourceRegistry` | Collections such as `Lights`, or `Endpoint` and `Inventory` from `hueify.clip` |
| `EventStream`, `ResourceId`, `Transition`, `FrameSource` | `hueify.clip.EventStream`, `hueify.clip.ResourceId`, `hueify.duration.Duration`, `hueify.entertainment.FrameSource` |
| `hueify.color.Color` as an input type | `hueify.color.ColorLike` |
| `to_xy(value)`, `rgb_to_xy(rgb)`, `hex_to_rgb(text)` | `to_color(value).xy`, `to_color(rgb).xy`, `to_rgb(text)` from `hueify.color` |
| `xy_to_rgb(xy)`, `xy_to_hex(xy)` | `Color(xy).rgb`, `Color(xy).hex` at full brightness |
| `kelvin_to_mirek(k)`, `mirek_to_kelvin(mk)` | `Color.from_kelvin(k).mirek`, `Color.from_mirek(mk).kelvin` |

### Events and entertainment

- Replace `hue.on(ResourceType.LIGHT, handler)` with a loop over `hue.lights.watch()`.
  For all resources, iterate over `hue.watch()`. Both connect automatically. Callbacks
  such as `hue.lights.on_change(handler)` are
  [deprecated](#after-v0120-from-callbacks-to-watch).
- Move `start_stream`, `stop_stream` and connection callbacks to
  [`hue.events`](guides/events.md). Use `await hue.events.start(timeout_seconds=5)`
  to wait for a connection and `await hue.events.stop()` to pause. Closing `Hue` is final.
- Replace `StreamEvent.RETRY` subscriptions with a loop over `hue.events.watch_retries()`,
  which needs a version after `0.12.0`.
  Rename `delay`, `connect_timeout` and `read_timeout` with the suffix `_seconds`.
- Find an area with `area = await hue.entertainment.by_name("TV")`. Check
  `(await area.read()).is_streaming` and use [`async with area.stream(rate=30)`](guides/entertainment.md)
  to start and stop it. Catch `HueifyError` for bridge failures.
  For custom frames, use `encode_frame(..., color_space=space)` and replace
  `protocol.BLACK` with `to_stream_rgb("black")` from `hueify.entertainment`.

The older guides below use the API of their respective releases.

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
