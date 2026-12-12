# Changelog

All notable changes are recorded here. Record new changes under **Unreleased**
in the same commit. Mark incompatible changes **Breaking** and link to migration
instructions in [the migration guide](docs/migration.md). At release time, move
the entries under a version and date and start a new Unreleased section.

## Unreleased

### Breaking

The [migration guide](docs/migration.md#from-v0110-to-the-next-release) lists the
replacement for every removed call.

- `Hue` replaces `Hueify`. You look a resource up once and call its commands:
  `await desk.on(brightness=60)` instead of `hue.lights.turn_on(light.id, ...)`.
  Commands raise on bridge errors instead of returning a response to check.
- Name lookups are exact, apart from case and surrounding spaces. Similar names
  are no longer accepted.
- Every namespace moved to a typed endpoint under `hue.clip`. Shortcuts such as
  `homekit.reset()` are now an `update()` with the request model. `update()`
  takes exactly the model of its endpoint, not a subclass.
- `hueify.models` is now `hueify.clip.models`. `hueify.http`, `hueify.sse`,
  `hueify.resources` and the `*Namespace` classes are gone. The root exports
  only what an application needs; `Light`, `Room`, `Scene` and others are
  handles there, not models.
- `hue.motions`, `hue.temperatures` and `hue.light_levels` are now
  `hue.motion_sensors`, `hue.temperature_sensors` and `hue.light_level_sensors`.
- `Color` replaces the conversion functions in `hueify.color`.
- `hue.events` owns the event stream, including `start()`, `stop()`,
  `on_connection_change()` and `on_retry()`. `StreamEvent` is gone. Timeouts and
  delays name their unit, such as `timeout_seconds` and `delay_seconds`.
- Closing a client closes its event stream for good. Use `hue.events.stop()`
  for a pause.
- Entertainment streams start from an area, `area.stream()`, and raise
  `HueifyError` subclasses instead of `httpx2` exceptions.

### Added

- Typed handles for lights, rooms, zones, scenes, smart scenes, devices,
  buttons, sensors and entertainment areas, with `read()`, `watch()` and
  `on_change()`. Collections read all states at once with `read_all()`.
- `room.lights` and `room.scenes` find only what belongs to the room, and
  `room.lights.watch()` follows its lights.
- `Color` accepts RGB, hex, names, CIE xy, kelvin and mirek, and every command
  also takes a name, a hex string or an RGB tuple directly.
- `hue.buttons.by_name("Hall switch", control=2)` picks one button of a switch.
- `AuthenticationError`, `BridgeConnectionError`, `PartialFailureError` and
  `UnsupportedCapabilityError`.
- `hue.raw` sends and returns plain JSON.
- A slow iterator receives `EventOverflowError` instead of blocking others.
- CI type-checks the whole package and checks its architecture with Smelt.

### Fixed

- Reading an empty room or zone returns its ID and name, just like `read_all()`.
- Typed writes reject payloads for a different endpoint before sending a
  request.
- Reconnecting keeps an explicitly supplied policy even if it evaluates to
  false.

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
