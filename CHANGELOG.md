# Changelog

All notable changes are recorded here. Record new changes under **Unreleased**
in the same commit. Mark incompatible changes **Breaking** and describe right here how
to adapt existing code. At release time, move the entries under a version and date and
start a new Unreleased section.

## Unreleased

### Added

- `HandshakePhase` can be imported from `hueify.clip`, next to `RetryEvent`.
- `RawResponse` in `hueify.clip` names the `data` and `errors` of every `hue.raw` answer.

### Changed

- **Breaking for type checkers:** `hue.raw` returns `RawResponse`, and the JSON fields of
  `BehaviorScript`, `BehaviorInstance`, their events and `BehaviorInstanceUpdate` are
  `dict[str, JsonValue]` instead of `dict[str, Any]`. The values at runtime stay the same.
  Where a type checker now objects to nested values, check their type first or validate
  them, for example with `m.Light.model_validate(payload["data"][0])`.
- `BehaviorInstanceUpdate` turns UUIDs and enums in `configuration` into JSON when you
  create it. A value without a JSON form now raises `ValidationError` there instead of
  failing when the request is sent. Type checkers ask for JSON values, such as `str(room.id)`.
- **Breaking:** `hue_app_key` and `hue_client_key` of the credentials that `setup()` returns
  and `hue.clip.credentials` holds are a Pydantic `SecretStr`. Printing, logging or
  serializing the credentials now shows `**********` instead of the keys. Where you store,
  compare or pass on a key, read it with `credentials.hue_app_key.get_secret_value()`.
  `hue_client_key` can still be `None`. `Hue()`, the environment and `.env` keep taking
  plain strings, and `setup()` still prints the real values.
- Share an HTTP/2 connection between REST requests and the event stream by default.
  Commands after an idle period can reuse the open connection and skip the TLS handshake.
  A connection error or network read timeout can interrupt both the stream and REST requests in flight.
- When a source or the connection makes an entertainment stream stop sending, the log
  record has the level `ERROR` and includes the traceback. `stream.error` and `wait_closed()`
  keep reporting the error.
- `AnyHueEvent` and `AnyHueResource` in `hueify.clip.models` are `type` aliases. Annotations and
  `TypeAdapter` work as before. JSON schemas of models that use them now refer to the union
  under `$defs`. To inspect the union at runtime, read `AnyHueEvent.__value__`.
- Classes and functions carry no docstrings anymore, except Protocols and abstract methods.
- Remove the `docs` folder. The README and the [examples](examples) show how to use Hueify.
  The [0.13.0 guides](https://github.com/mathisarends/hueify/tree/v0.13.0/docs/guides) stay available under their release tag.

### Fixed

- Pressing Ctrl+C while `setup()` waits for the link button stops the setup. Before, the setup
  could still register an app key on the bridge and then exit without showing it.

### Development

- Upgrade to Smelt 0.43.0. The House Style in `.smelt/style.yml` replaces `.smelt/base.yml`, and CI
  and the commit hooks check it with `smelt style sync --check --active`.
  Of the architecture checks, only import cycles, the optional `cryptography` import and the ban
  on importing `examples` from the library remain.
  Run `uv sync --locked --extra entertainment` and `uv run --locked smelt skill install --force`.
- Upgrade to Smelt 0.42.0. The shared policy now rejects Markdown files that `docs.allow` in
  `smelt.yml` does not list, and limits prose in `README.md` and `AGENTS.md`.
  Run `uv sync --locked --extra entertainment` and `uv run --locked smelt skill install`.
- Upgrade to Smelt 0.40.0. The shared policy now limits each branch to 10 statements.
  Run `uv sync --locked --extra entertainment` and `uv run --locked smelt skill install`.
- Upgrade to Smelt 0.39.0. Hueify now also rejects nested classes and local helpers that use
  nothing from the code around them. Run `uv sync --locked --extra entertainment` and
  `uv run --locked smelt skill install`.
- Upgrade to Smelt 0.38.0, which no longer has `smelt verify`. CI and the commit hooks now run
  `smelt policy check --active`, Ruff and `smelt check` separately. Ruff is a direct development
  dependency, and `.smelt/ruff.toml` belongs to Hueify instead of the Smelt Policy.
  Run `uv sync --locked --extra entertainment` and `uv run --locked smelt skill install`.
- Upgrade to Smelt 0.37.0. Run `uv sync --locked --extra entertainment` and
  `uv run --locked smelt skill install`.
- Upgrade to Smelt 0.36.0. The shared settings moved to `.smelt/base.yml` and `.smelt/ruff.toml`,
  and `smelt verify` checks them together with Ruff, formatting and Smelt, both in CI and in the
  commit hook. The commit hooks now take Ruff from the lockfile.
  **Breaking for local Smelt customizations.** Run `uv sync --locked --extra entertainment` and
  `uv run --locked smelt skill install`. Use `on` and `off` instead of severities in `smelt.yml`,
  drop `--fail-on`, and run `uv run --locked smelt policy sync` instead of `house-policy sync`.
- Upgrade to Smelt 0.34.0. Hueify now also rejects `contextlib.suppress(Exception)`,
  `model_copy(update=...)` where `copy.replace` works, and optional collection parameters
  that treat `None` like an empty collection. The shared settings are checked in as
  `smelt.base.yml` and `ruff.base.toml`, and CI runs them through the shared `style.yml`
  workflow. After an upgrade, run `uv run --locked house-policy sync`.
- Upgrade to Smelt 0.33.0, which accepts the name `.pre-commit-config.yaml`, so its exception
  is gone. Hueify now also rejects settings fields that hold an app key or client key as a
  plain string, tests that import another test module, and methods that name their own class
  as the return type instead of `Self`.
- Upgrade to Smelt 0.32.0, which follows the inherited `_clip`, so its exception is gone.
  Hueify now also rejects duplicate `StrEnum` classes, mutually exclusive boolean parameters,
  repeated `Annotated` parameter types and mutable fields on frozen Pydantic models.
  Discriminated unions that name a field use `type`.
- Upgrade to Smelt 0.31.0. `smelt.yml` keeps only Hueify's own settings and
  inherits the rest from the House Policy. Module-level Pydantic type adapters end in
  `_ADAPTER`. Every `README.md` needs a word budget, and paragraphs stay within 50 words.
  Module names have at most two parts, and sibling modules that are imported together
  share no prefix. The examples `rooms_and_zones.py`, `sensors_and_devices.py` and
  `server_sent_events.py` are now `groups.py`, `devices.py` and `events.py`.
- Upgrade to Smelt 0.30.0. Hueify now checks for repeated numeric factors across functions,
  inline lookup tables embedded in larger expressions, and a bare `return` that hides the
  choice between two final calls.
- Upgrade to Smelt 0.29.0. Hueify now also checks for long or nested conditions, strings that
  stand for a fixed set of values, parallel mappings, unnamed test cases, `any()` assertions
  that hide the compared values, and polling loops without a deadline. It expects literal
  constants before the classes and functions they can precede, and module loggers named `logger`.
  **Breaking for local Smelt customizations.** Run `uv sync --locked --extra entertainment`
  and `uv run --locked smelt skill install --force`, which replaces the bundled guides with
  `smelt rules` and `smelt explain`.
- Upgrade to Smelt 0.27.0 and enforce its new checks for unpacked generators, untyped
  dictionaries in results and fields, sleeping tests and assertions on run time.
  **Breaking for local Smelt customizations.** Run `uv sync --locked --extra entertainment`
  and `uv run --locked smelt skill install --force`. The `frameworks` rules are now named
  after their library; rename them with `uv run --locked smelt config migrate --write`.
- Entertainment stream tests wait for frames and check the frame rate on a virtual clock.
- Upgrade to Smelt 0.26.0 and its YAML version 4. The house policy now forbids comments and
  module docstrings and keeps docstrings only on interfaces. Hueify also enforces absolute
  imports, `match` for type dispatch, named validation steps, the project exception hierarchy,
  dead-code and facade checks, and fails on every former hint.
  **Breaking for local Smelt customizations.** Run `uv sync --locked --extra entertainment`
  and `uv run --locked smelt skill install --force`. Record exceptions as reasoned `ignore`
  entries in `smelt.yml`; inline `# smelt: ignore` does not hide comment findings.
- Event stream and SSE tests drive the code through a scripted transport instead of private
  attributes. The CI workflow is now `.github/workflows/ci.yml`.
- Upgrade to Smelt 0.25.0 and move the shared policy, local config and inline exceptions to v3.
  **Breaking for local Smelt customizations.** Run `uv sync --locked --extra entertainment`
  and `uv run --locked smelt skill install --force`. Migrate any local v2 policy with
  `uv run --locked smelt config migrate --review-v3` and `uv run --locked smelt config migrate --write`.
  Use full rule names in commands and inline exceptions, give each exception a reason and
  update JSON consumers to read `rule` in findings and `name` in catalog entries.
- Check that importing Hueify or its onboarding helpers keeps the `entertainment` extra unloaded.
  Only the DTLS crypto adapter may import `cryptography` directly. The color module's
  named imports from the CLIP package are limited to `ColorXY`.
- Review repeated test cleanup by module and flag long constructors and duplicated test doubles.
- Remove the CLIP benchmark.

## 0.13.0 - 2026-12-13

### Breaking

`watch()` is now the only way to receive events. Callback registration is gone.

| Removed | Replacement |
| --- | --- |
| `@desk.on_change`, `desk.on_change(fn)`, also on collections such as `hue.buttons` | `async for change in desk.watch(): await fn(change)` |
| `hue.events.on("*", fn)` | `async for change in hue.watch(): await fn(change)` |
| `hue.events.on("light", fn)` | `async for change in hue.lights.watch(): await fn(change)` |
| `hue.events.on("contact", fn)` and other types without a handle | `async for change in hue.clip.events.watch("contact", m.ContactEvent): await fn(change)` with `from hueify.clip import models as m` |
| `hue.events.on_connection_change(fn)` | `async for status in hue.events.watch_connection(): await fn(status)` |
| `hue.events.on_retry(fn)` | `async for retry in hue.events.watch_retries(): await fn(retry)` |
| `off_change`, `off`, `off_connection_change`, `off_retry` | Leave the `async with` block, call `aclose()`, or cancel and await the task that iterates |
| `hue.events.ensure_started()` | `await hue.events.start()`. Resource watches connect on their own |
| `EventHandler`, `ConnectionHandler`, `RetryHandler` | Annotate the function with its event type, such as `LightEvent`, `ConnectionStatus` or `RetryEvent` |
| `AsyncGenerator[LightEvent]` as the type of `watch()` | `Watch[LightEvent]` from `hueify`. `async for`, `anext()`, `aclose()` and `contextlib.aclosing()` still work, `asend()` and `athrow()` don't |

A callback ran in the background. A loop needs a task that your application owns:

```python
# Before
async with Hue() as hue:
    hue.lights.on_change(on_light)
    hue.buttons.on_change(on_button)
    await serve()


# After
async def follow_lights(hue: Hue) -> None:
    async for change in hue.lights.watch():
        await on_light(change)


async def follow_buttons(hue: Hue) -> None:
    async for change in hue.buttons.watch():
        await on_button(change)


async with Hue() as hue, asyncio.TaskGroup() as tasks:
    tasks.create_task(follow_lights(hue))
    tasks.create_task(follow_buttons(hue))
    tasks.create_task(serve())
```

Check these differences when you replace a callback:

- **Registered before a write:** a watch subscribes on its first read. Where a callback had to
  see the effect of the next command, use `async with desk.watch() as changes:` and send the
  command inside the block. This also replaces `await hue.events.start(...)` before the write.
- **Exceptions:** an exception in a callback was logged. In a loop it ends the task and reaches
  its owner, and so do a rejected key and used-up retries. Catch what the loop should survive.
- **Slow consumers:** a slow callback held up the stream. A watch that falls more than
  `event_queue_size` events behind raises `EventOverflowError`. Start long work in a separate
  task, or enter a new watch and read the current state again.
- **Order:** callbacks for one event finished before the next event began, and connection
  callbacks ran after earlier events. Separate watches don't wait for each other. If you reload
  state on reconnect, [cancel and await the old consumer first](https://github.com/mathisarends/hueify/blob/v0.13.0/docs/guides/events.md#reload-state-after-an-outage).
- **First status:** `watch_connection()` begins with the current status, which is usually
  `connected=False`. The callback only reported changes.
- **`hue.events.pending_events`** now counts the unread events of all resource watches instead of
  the events waiting for callbacks.

### Added

- Enter a watch to subscribe before you trigger a change. `async with desk.watch() as changes`
  waits for the connection, receives changes that arrive during the next command and
  ends the subscription with the block.
- `hue.events.watch_connection()` follows the connection, beginning with its current status.
  `hue.events.watch_retries()` follows retries of the event stream and of entertainment
  handshakes, without opening the event stream.
- `hue.clip.events.watch()` accepts an async function that looks up the IDs to follow.
- `await hue.home.off()` switches off every light of the bridge with one request,
  including lights without a room. `hue.home` takes the same commands as a room.
- Use `hue.groups` to list, find, read and watch rooms and zones together.
  `await hue.groups.by_id(id)` resolves the kind and returns a `Room` or `Zone`.
  Import `Group`, `Groups` and `GroupEvent` directly from `hueify`.

### Fixed

- `room.lights.watch()` and `zone.lights.watch()` buffer only events of their own lights.
- `stop()` and `close()` end iterators at once instead of after their buffered events.
- `Hue(transport=...)` carries the event stream as well as REST requests.
- `ReconnectPolicy` rejects delays and timeouts that are not positive and finite.
  `initial_backoff=0` used to end the stream after 1,024 failures. Pass a short
  delay such as `0.1` instead.
- An event ID that HTTP cannot carry no longer blocks every reconnect.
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

See [Migrating from 0.11.0 to 0.12.0](https://github.com/mathisarends/hueify/blob/v0.13.0/docs/migration.md#from-v0110-to-v0120) for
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

The [migration guide](https://github.com/mathisarends/hueify/blob/v0.13.0/docs/migration.md#from-v0100-to-v0110) describes the required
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

The [migration guide](https://github.com/mathisarends/hueify/blob/v0.13.0/docs/migration.md#from-v090-to-v0100) describes the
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
