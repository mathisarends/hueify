# Changelog

All notable changes are recorded here. Record new changes under **Unreleased**
in the same commit. Mark incompatible changes **Breaking** and link to migration
instructions in [the migration guide](docs/migration.md). At release time, move
the entries under a version and date and start a new Unreleased section.

## Unreleased

### Breaking

The [migration guide](docs/migration.md#after-v0100) describes the required
changes.

- Hueify uses [`httpx2`](https://github.com/pydantic/httpx2) instead of `httpx`
  and `httpx-sse`. Transport and HTTP status errors are `httpx2` exceptions, and
  `timeout=` and `transport=` take `httpx2` objects. `verify_ssl=True` verifies
  against the operating system's trust store instead of the `certifi` bundle.

### Changed

- The event stream retries errors it did not anticipate under the reconnect
  policy instead of stopping. Only a rejected application key or an exhausted
  `max_retries` ends it.

### Fixed

- A quiet event stream is reopened at once after `read_timeout` instead of
  waiting out a backoff. It no longer emits `StreamEvent.RETRY` or counts
  towards `max_retries`, so `max_retries=0` no longer ends the stream on silence.
- A bridge that accepts the connection but never answers is reported as a
  failure in `last_error` instead of being mistaken for a quiet stream.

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
