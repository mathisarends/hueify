# Events

Call `watch()` on what you want to follow and iterate over it:

```python
from hueify import Hue

async with Hue() as hue:
    desk = await hue.lights.by_name("Desk")
    async for change in desk.watch():
        if change.brightness is not None:
            print(change.brightness)
```

| Call | Changes of |
| --- | --- |
| `desk.watch()` | One light |
| `hue.lights.watch()` | All lights |
| `office.lights.watch()` | Lights in the room or zone when the watch starts |
| `office.watch()` | The room itself, such as its name or members |
| `hue.groups.watch()` | All rooms and zones, as `RoomEvent` and `ZoneEvent` (both inherit from `GroupEvent`) |
| `hue.watch()` | Everything |

All top-level collections and individual handles support `watch()`. Calling it sends
nothing yet. The first read subscribes and opens the connection, which all watches share
until you stop the stream or close the client.

## Subscribe before you trigger a change

A watch that nobody reads yet misses changes, even while the client is connected. Enter it
with `async with` if a change must not slip through:

```python
import asyncio

async with asyncio.timeout(5), desk.watch() as changes:
    await desk.on()
    async for change in changes:
        if change.is_on is True:
            break
```

The block starts once the watch is subscribed and the connection is open, so it also
receives a change that arrives during `desk.on()`. Leaving the block ends the watch, even
after `break`, a timeout or an exception.

This tells you that the light reported a matching change. It doesn't tell you who caused
it, and a light that was already on may report nothing. Hence the timeout.

## Run several consumers

Give every consumer a task of its own. They share one connection, and a slow one doesn't
hold up the others:

```python
async def watch_buttons(hue: Hue) -> None:
    async for change in hue.buttons.watch():
        await handle_button(change)


async def watch_lights(hue: Hue) -> None:
    async for change in hue.lights.watch():
        await handle_light(change)


async with Hue() as hue, asyncio.TaskGroup() as tasks:
    tasks.create_task(watch_buttons(hue))
    tasks.create_task(watch_lights(hue))
```

If a consumer raises, the task group stops the others and passes the error on.

Each watch keeps its changes in order, but separate watches don't wait for each other. If
the order across resource types matters, iterate over `hue.watch()` in one task and check
the type of each event.

A loop sees the next change only after its body has finished. Start long work in a separate
task, so that a later change can still end it. The button in
[server_sent_events.py](../../examples/server_sent_events.py) starts and stops a light show
this way.

## End a watch

| How | When the watch ends |
| --- | --- |
| Leave the `async with` block | At once |
| `await changes.aclose()`, also through `contextlib.aclosing` | At once. Repeating it is harmless |
| Cancel the task that iterates | With the next `await` in that task |
| `break` without a block | Once Python deletes the watch, which may be later |

Ending one watch leaves the others and the connection alone. A watch serves one consumer
and can't be reused, so call `watch()` again for the next one.

You can limit a single read with `asyncio.timeout()`. Inside the block you may then
read again. Without a block, the timeout ends the watch.

## What an event contains

Every resource type has its own event class, such as `MotionEvent`, `ButtonEvent` or
`SmartSceneEvent`. An event carries only what changed; absent fields are `None`.

| Field | Meaning |
| --- | --- |
| `event.id` | The resource that changed |
| `event.type` | Its type, such as `light` |
| `event.operation` | `add`, `update` or `delete`; newer firmware may send others |
| `event.creationtime` | When the bridge recorded the change |

A delete event may contain nothing but the ID and type:

```python
async for change in hue.lights.watch():
    if change.operation == "delete":
        print("Removed light:", change.id)
```

Types that Hueify doesn't know yet arrive as `HueEvent` with all their fields. A
malformed event is logged and skipped; the valid ones next to it still arrive.

To follow a resource without a handle, filter by type, model and optionally by ID:

```python
from hueify.clip import models as m

async for change in hue.clip.events.watch("contact", m.ContactEvent):
    print(change.id, change.contact_report)
```

## Notice failures

Hueify retries lost connections on its own. A rejected application key or used-up retries
end the stream for good. Where you hear about that depends on the call:

| Call | Reports |
| --- | --- |
| `async for change in hue.lights.watch()` | Every final failure, after the changes that arrived before it |
| `async with hue.lights.watch()` | The same, and it raises while entering if the stream ends before it is connected |
| `await hue.events.start(timeout_seconds=5)` | Failures until the first connection |
| `await hue.events.start()` | Nothing. It only schedules the connection |
| `hue.events.watch_connection()` | Only whether the connection is open, not why it ended |

A service that runs for a long time should therefore keep a resource watch in a task it
owns. If the bridge rejects the key, that task raises `StreamAuthenticationError`.

Entering a watch has no timeout of its own, because retries may continue forever. Set one
with `asyncio.timeout()`.

## Control and observe the connection

You don't have to start anything, but you can. `await hue.events.start(timeout_seconds=5)`
waits for the first connection. On timeout it raises the latest connection error or
`TimeoutError`, and retries continue in the background.

To wait for a later reconnect, use `await hue.events.wait_connected(timeout_seconds=5)`.
It returns `False` on timeout or when the stream stops before reconnecting.
Use `timeout_seconds=0` to check immediately.

| Property | Meaning |
| --- | --- |
| `hue.events.running` | The stream is connected or reconnecting |
| `hue.events.connected` | The connection is open right now |
| `hue.events.status` | `connected`, `since` and `last_event_at` in one snapshot |
| `hue.events.last_event_at` | When the bridge last sent something |
| `hue.events.last_error` | The latest failure, cleared after recovery |
| `hue.events.pending_events` | Unread events of all resource watches together. An event counts once per watch |

`hue.events.watch_connection()` starts with the current status and then reports every change:

```python
async def report_connection(hue: Hue) -> None:
    async for status in hue.events.watch_connection():
        print("Connected" if status.connected else "Disconnected", "since", status.since)
```

It doesn't open the connection itself and keeps running after `stop()`, so a single watch
covers startup, reconnects and a later restart. It ends when you close the client.

## Reconnects

A lost connection is reopened with growing, randomized delays. By default, Hueify keeps
trying until it connects, you stop it or the bridge rejects the key. Watches stay
subscribed meanwhile.

### Reload state after an outage

The bridge closes short gaps from a small buffer, but a longer outage loses events for
good. If you keep a local copy of the state, reload it whenever the connection is back:

```python
async def mirror_lights(hue: Hue) -> None:
    # Subscribe first, so that no change falls between reading and watching.
    async with hue.lights.watch() as changes:
        await reload_all(hue)
        async for change in changes:
            apply(change)


async def keep_mirror(hue: Hue, tasks: asyncio.TaskGroup) -> None:
    await hue.events.start(timeout_seconds=5)
    mirror: asyncio.Task[None] | None = None
    async for status in hue.events.watch_connection():
        if not status.connected:
            continue
        if mirror is not None:
            mirror.cancel()
            await asyncio.wait([mirror])
        mirror = tasks.create_task(mirror_lights(hue))
```

The old consumer has to finish before the new one reloads. A connection status alone doesn't
tell you whether another task has already applied the changes from before the outage.

### Limit and observe retries

```python
from hueify import Hue, ReconnectPolicy


async def report_retries(hue: Hue) -> None:
    async for retry in hue.events.watch_retries():
        print(retry)  # SSE: retrying 1/3 in 4.2s


async with Hue(reconnect=ReconnectPolicy(max_retries=3)) as hue:
    ...
```

`max_retries` counts per outage and resets once the connection is open. `0` disables
retries.

| `RetryEvent` field | Meaning |
| --- | --- |
| `source` | `sse` or `entertainment` |
| `attempt` | Starts at 1 |
| `max_retries` | `None` means unlimited |
| `delay_seconds` | Wait before this retry |
| `phase`, `area_id` | Handshake step and area, for entertainment only |

[Entertainment](entertainment.md) handshakes report their retries to the same watch, even
if the event stream isn't running. They retry immediately, so their delay is zero, and they
count attempts per `phase`: `cookie`, `server_hello` or `server_finished`.

Retries and connection changes come from Hueify and not from the bridge, so `hue.watch()`
doesn't report them.

### Quiet streams

The bridge sends nothing while nothing changes, so silence says little about the
connection. After 90 quiet seconds, Hueify reopens the stream immediately. This is not
a failure: it triggers no retry event and uses no retry, but `watch_connection()` reports
that the stream closed and opened.

`ReconnectPolicy(read_timeout_seconds=…)` changes the interval. A higher value means
fewer reconnects but later detection of dead connections.

### Reconnect policy

All values are in seconds, except the factor and the retry count.

| `ReconnectPolicy` field | Default | Meaning |
| --- | --- | --- |
| `initial_backoff` | `1.0` | Delay before the first retry. Each delay is randomized between half and all of it |
| `backoff_factor` | `2.0` | Growth of the delay with every further retry, at least 1 |
| `max_backoff` | `30.0` | Upper limit of the delay |
| `healthy_after` | `30.0` | A connection that held this long resets the delay, so the next failure starts a new outage |
| `connect_timeout_seconds` | `10.0` | Time to open a connection |
| `read_timeout_seconds` | `90.0` | Silence after which an open stream is reopened |
| `max_retries` | `None` | Retries per outage. `None` retries forever, `0` never. Reopening a quiet stream doesn't count |

Delays and timeouts must be positive, `healthy_after` must not be negative.

## Order and backpressure

Every watch has its own buffer and holds only matching events, in the order they arrive.

| Watch | Buffer | A consumer that falls too far behind |
| --- | --- | --- |
| Resources | 256 events, or `Hue(event_queue_size=512)` | Gets the buffered events, then `EventOverflowError`. Enter a new watch and read the current state |
| `watch_connection()`, `watch_retries()` | 16 | Misses the oldest entries and always gets the latest |

## Stop and restart

`await hue.events.stop()` closes the connection. It ends every resource watch without an error
and discards events that nobody has read. `watch_connection()` and `watch_retries()` continue.
If you call `start()` or `watch()` during the cleanup, the new connection opens right after it.

`await hue.close()` is final. It ends all watches, and later ones raise `RuntimeError`.

Runnable scripts: [live_state.py](../../examples/live_state.py) and
[server_sent_events.py](../../examples/server_sent_events.py).
