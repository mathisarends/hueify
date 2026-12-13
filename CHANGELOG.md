# Changelog

All notable changes are recorded here. Record new changes under **Unreleased**
in the same commit. Mark incompatible changes **Breaking** and link to migration
instructions in [the migration guide](docs/migration.md). At release time, move
the entries under a version and date and start a new Unreleased section.

## Unreleased

### Deprecated

- Callback registration and removal: `on_change`, `off_change` and the `on`, `off`,
  `on_connection_change`, `off_connection_change`, `on_retry` and `off_retry` methods of
  `hue.events`. They still work and raise a `DeprecationWarning`. A later breaking release
  will remove them together with `EventHandler`, `ConnectionHandler` and `RetryHandler`.
  See [how to replace them with `watch()`](docs/migration.md#after-v0120-from-callbacks-to-watch).

### Added

- `await hue.home.off()` switches off every light of the bridge with one request,
  including lights without a room. `hue.home` takes the same commands as a room.
- Enter a watch to subscribe before you trigger a change. `async with desk.watch() as changes`
  waits for the connection, receives changes that arrive during the next command and
  ends the subscription with the block.
- `hue.events.watch_connection()` follows the connection, beginning with its current status.
  `hue.events.watch_retries()` follows retries of the event stream and of entertainment
  handshakes, without opening the event stream.
- `hue.clip.events.watch()` accepts an async function that looks up the IDs to follow.
- Use `hue.groups` to list, find, read and watch rooms and zones together.
  `await hue.groups.by_id(id)` resolves the kind and returns a `Room` or `Zone`.
  Import `Group`, `Groups` and `GroupEvent` directly from `hueify`.

### Changed

- `watch()` returns a `Watch` instead of an async generator. `async for`, `anext()`,
  `aclose()` and `contextlib.aclosing()` work as before. Replace `AsyncGenerator[LightEvent]`
  annotations with `Watch[LightEvent]`, imported from `hueify`.
- Iterators receive events as they arrive instead of after the callbacks for earlier
  events. A change can now reach a `watch()` loop before an `on_change` handler.

### Fixed

- A busy callback no longer holds up iterators, their reconnects or their errors.
- `room.lights.watch()` and `zone.lights.watch()` buffer only events of their own lights.
- `stop()` and `close()` end iterators at once instead of after their buffered events.
- `Hue(transport=...)` carries the event stream as well as REST requests.
- `ReconnectPolicy` rejects delays and timeouts that are not positive and finite.
  `initial_backoff=0` used to end the stream after 1,024 failures. Pass a short
  delay such as `0.1` instead.
- An event ID that HTTP cannot carry no longer blocks every reconnect.
- A stalled `on_retry` handler no longer collects one task per retry. Each handler
  gets its retries in order, and the oldest are dropped if it falls 16 behind.
- `stop()` and `close()` no longer hang when a connection handler waits for an event
  handler to clean up. Connection handlers have five seconds to return.
- `start()` and `watch()` during a running `stop()` open a new connection after the
  cleanup instead of joining the old one. `running` is false once a stop begins.
- `stream.set()` and `stream.set_all()` raise once the entertainment sender has failed.
- `stream.run()` raises if the stream isn't open, another source is running or the
  source is async. It used to return, freeze the first source or never paint.
- `hue.close()` closes open entertainment streams and releases their areas.
- An area is released if the bridge started it but the reply got lost, unless another
  application is streaming to it.

## 0.12.0 - 2026-12-12

### Breaking

- `Hue` replaces `Hueify`. Look up a handle with `await hue.lights.by_name("Desk")`
  or `hue.lights.by_id(id)`, then call `await desk.on(brightness=60, fade=2)`.
  Names match exactly after trimming and case folding. Commands raise on failure.
- `list()` returns handles, `read_all()` returns snapshots. Use `hue.clip` for
  typed bridge responses and `hue.raw` for JSON. Models live in `hueify.clip.models`.
- Subscribe with `watch()` or `on_change()`. Manage reconnects through
  `hue.events` and start entertainment sessions with `area.stream()`.
- RGB channels, kelvin and mirek require integers.

See [Migrating from 0.11.0 to 0.12.0](docs/migration.md#from-v0110-to-v0120) for
renamed calls, imports and error handling.

### Added

- Scope lights and scenes to a room or zone. Select a switch button by `control`.
- Pass a `Color`, a name, hex or an RGB tuple to light commands.
- Slow event iterators raise `EventOverflowError` without blocking other subscribers.

### Fixed

- Reading an empty room or zone returns its ID and name, just like `read_all()`.
- Event iterators deliver queued changes before reporting a terminal connection error.
- `wait_connected()` returns when the stream stops and checks immediately with a zero timeout.
- A blank `HUE_CLIENT_KEY` in `.env` no longer blocks clients without entertainment streaming.
- Typed writes reject mismatched request models before sending them.
- Reconnects preserve explicitly supplied policies even when they evaluate to false.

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
