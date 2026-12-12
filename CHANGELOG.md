# Changelog

All notable changes are recorded here. Record new changes under **Unreleased**
in the same commit. Mark incompatible changes **Breaking** and link to migration
instructions in [the migration guide](docs/migration.md). At release time, move
the entries under a version and date and start a new Unreleased section.

## Unreleased

### Breaking

- Six top-level imports now refer to SDK handles. For the Pydantic snapshots,
  change `from hueify import Device, Light, Room, Scene, SmartScene, Zone` to
  `from hueify.models import Device, Light, Room, Scene, SmartScene, Zone`.
  This also applies to annotations, `isinstance` checks and validation code
  that keeps using the native `Hueify` client.
- Native `update()` on lights, rooms, zones, scenes and entertainment areas now
  takes `resource_id=` in place of `light_id=`, `group_id=`, `scene_id=` or
  `area_id=`. The same rename applies to `apply()` and `is_on()` on lights,
  rooms and zones and to `toggle()` on rooms and zones. Positional IDs still
  work. The scene lookup filter remains `group_id=`.
- Typed `update()` requires the endpoint's exact request class, including for
  custom subclasses. Use `EnabledUpdate` on enable-only endpoints,
  `MotionUpdate` on motion and `BehaviorInstanceUpdate` on behavior instances.
  The latter two now share `EnabledRequest` with `EnabledUpdate` and no longer
  inherit from it. `SmartSceneCreate` is separate from `SmartSceneUpdate`.
  Pass the update model for PUT and the create model for POST. For firmware
  extensions, pass a dictionary to `hue.raw.put(path, data)`.
- Constructing a `ResourceRegistry` with duplicate endpoint types now raises
  `ValueError`. Supply a single namespace per resource type.
- Closing a client permanently closes its event stream. Use
  `await hue.events.stop()` for a temporary pause and `await hue.events.start()`
  to restart. Open a new client after `close()`.
  See the [SDK migration guide](docs/migration.md#typed-hue-sdk).
- Stream timeouts and retry delays now name their unit in seconds. Pass RGB
  channels and the frame color space by keyword. Two incidental model import
  paths were removed. See the [API migration table](docs/migration.md#stream-timing-colors-and-model-imports).
- Several low-level entertainment constants moved or became private. See the
  [import changes](docs/migration.md#entertainment-constants). Existing imports
  from `hueify` and `hueify.entertainment` continue to work.

### Added

- `Hue` provides typed handles, exact name and UUID lookup, room-scoped lights
  and scenes, sensor discovery via owning devices, reusable `Color` values
  and fresh state with `read()` and `read_all()`. Handle commands raise on
  bridge errors, including partial responses. The existing `Hueify` API
  remains available directly and as `hue.clip`. Use `hue.raw` for JSON.
- Use `watch()` on the client, a collection or a handle, or register an
  `on_change` callback. Subscriptions start one shared connection. A slow
  iterator receives `EventOverflowError` when its own buffer fills.
- The SDK, its contract tests and the runnable examples are type-checked in CI.
- Import `to_stream_rgb` directly from `hueify.entertainment`.
- Smelt uses the shared house policy to check package dependencies, public
  imports and test quality in CI and in the local pre-commit hook.

### Fixed

- Typed writes reject payloads for a different endpoint before sending a
  request. Group and light overrides accept the shared ID keyword.
- Scene recall and SSE reconnection now keep explicitly supplied request and
  policy objects even when they evaluate to false.

## 0.11.0 - 2026-12-05

### Breaking

The [migration guide](docs/migration.md#from-v0100-to-v0110) describes the required
changes.

- Hueify uses [`httpx2`](https://github.com/pydantic/httpx2) for HTTP and SSE.
  Catch `httpx2` transport and HTTP status errors, pass `httpx2` objects to
  `timeout=` and `transport=`, and update HTTP logger names. With
  `verify_ssl=True`, Hueify uses the operating system's trust store.
- The event stream now retries unexpected errors according to the reconnect
  policy. A rejected application key still stops the stream immediately.
- After `read_timeout` on an open event stream, Hueify reconnects immediately
  without emitting `StreamEvent.RETRY` or consuming a retry. This also applies
  with `max_retries=0`. Use `on_connection_change` to observe these reconnects.

### Fixed

- A bridge that accepts the connection but never answers is reported as a
  failure in `last_error` and retried according to the reconnect policy.

## 0.10.0 - 2026-11-29

### Breaking

The [migration guide](docs/migration.md#from-v090-to-v0100) describes the
required changes and examples for agents and maintainers.

- Scene, room and zone creation require dedicated create models; typed writes
  validate request types and fields. Gradient and signaling write payloads use
  dedicated update models, and scene palette shapes have changed.
- Entertainment stream and frame brightness is now the keyword-only
  `brightness_fraction`; the same applies to `to_stream_rgb`.
- Unwrapped reads raise `BridgeError` for bridge errors, and ambiguous name
  lookups raise `AmbiguousResourceError` instead of choosing a candidate.
- Events use partial event models rather than writable update models; event
  delivery, reconnect ordering and shutdown have changed.
- Entertainment stream startup requires a successful bridge response and DTLS
  handshake; `wait_closed()` retains and raises a sender error after closing.
- Removed the `hueify` command, the `cli` install extra, and the `hueify.cli`
  module. Update scripts to use the Python API.

### Added

- Typed CLIP v2 resource namespaces, request and event models, mixed resource
  inventory, reference lookup and an explicit raw-resource escape hatch.
- Direct grouped-light commands; light effects, gradients, timed effects,
  power-up and signaling helpers; smart-scene and sensor commands.
- Scene lookup scoped to a room or zone, exact-only name lookup, configurable
  REST timeout, TLS verification and transport, and bounded SSE event queues.
- Async `StreamEvent.RETRY` notifications for SSE reconnects and entertainment
  handshakes.

### Fixed

- Preserve unknown resource types and event metadata, isolate malformed events,
  validate merged credentials, and improve SSE lifecycle handling.
- Confirm, retry, order and deduplicate DTLS handshake messages; reject failed
  entertainment-area starts and preserve stream errors and statistics.
- Apply the client's TLS verification settings to SSE, retry transient startup
  failures, and surface rejected application keys as `StreamAuthenticationError`.
- Surface entertainment-area release failures so callers can retry closing the
  stream.
- Recognize capability-only `effects_v2` actions and nested behavior instance
  dependee targets. Revalidate typed request models before sending writes.
- Reduce response parsing allocations and namespace overhead.
