# Events

```python
from hueify import Hue

async with Hue() as hue:
    desk = await hue.lights.by_name("Desk")
    async for event in desk.watch():
        if event.brightness is not None:
            print(event.brightness)
```

| Call | Changes of |
| --- | --- |
| `desk.watch()` | One light |
| `hue.lights.watch()` | All lights |
| `office.lights.watch()` | Lights in the room or zone when iteration starts |
| `office.watch()` | The room itself, such as its name or members |
| `hue.groups.watch()` | All rooms and zones, as `RoomEvent` and `ZoneEvent` (both inherit from `GroupEvent`) |
| `hue.watch()` | Everything |

All top-level collections and individual handles support `watch()`. An iterator
subscribes when you start iterating. All subscribers share one connection,
which stays open until you stop the stream or close the client.

Stopping the stream or closing the client ends the iteration and discards events
you haven't read. If the bridge connection fails and retries run out, the iterator
delivers them before raising the error.
To leave early, wrap the iterator in
`async with contextlib.aclosing(desk.watch()) as changes`.

## Register a callback

```python
from hueify import LightEvent

@hue.lights.on_change
async def on_light(event: LightEvent) -> None:
    print(event.id, event.is_on, event.brightness)

await hue.events.start(timeout_seconds=5)
await desk.on(brightness=60)
# Remove the callback when your application has finished listening.
hue.lights.off_change(on_light)
```

Register inside the running event loop. Registration schedules the connection
immediately. Use `await hue.events.start(timeout_seconds=5)` if a write must
wait until the connection opens. A callback of one resource can be removed
through any handle of that resource.

For all resource types, register `hue.events.on("*", handler)` and call
`await hue.events.start()`. This low-level registration leaves the connection
under your control. Remove it with `hue.events.off("*", handler)`.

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
@hue.lights.on_change
async def on_light(event: LightEvent) -> None:
    if event.operation == "delete":
        print("Removed light:", event.id)
```

Types that Hueify doesn't know yet arrive as `HueEvent` with all their fields. A
malformed event is logged and skipped; the valid ones next to it still arrive.

## Notice failures

Hueify retries lost connections on its own. A rejected application key or used-up retries
end the stream for good. Where you hear about that depends on how you listen:

| Call | Reports |
| --- | --- |
| `async for change in hue.lights.watch()` | Every final failure, whenever it happens |
| `await hue.events.start(timeout_seconds=5)` | Failures until the first connection |
| `await hue.events.start()` | Nothing. It only schedules the connection |

Callbacks don't hear about it either: if the first attempt is rejected, the connection
never opened, so not even a disconnect is reported. A service that runs for a long time
should therefore keep an iterator in a task it owns:

```python
async def follow_lights(hue: Hue) -> None:
    async for change in hue.lights.watch():
        print(change.id, change.brightness)


async with Hue() as hue, asyncio.TaskGroup() as tasks:
    tasks.create_task(follow_lights(hue))
    tasks.create_task(serve())
```

If the bridge rejects the key, the task raises `StreamAuthenticationError` and the group
ends. An intended `hue.events.stop()` ends the loop without an error.

## Wait for the connection

`await hue.events.start(timeout_seconds=5)` waits for the first connection. On timeout it
raises the latest connection error or `TimeoutError`, and retries continue in the background.

To wait for a later reconnect, use `await hue.events.wait_connected(timeout_seconds=5)`.
It returns `False` on timeout or when the stream stops before reconnecting.
Use `timeout_seconds=0` to check immediately. Inside a disconnect callback it
returns `False` immediately because reconnecting has to wait for the callback.

| Property | Meaning |
| --- | --- |
| `hue.events.running` | The stream is connected or reconnecting |
| `hue.events.connected` | The connection is open right now |
| `hue.events.status` | `connected`, `since` and `last_event_at` in one snapshot |
| `hue.events.last_error` | The latest failure, cleared after recovery |
| `hue.events.pending_events` | Events waiting for your handlers |

## Reconnects

A lost connection is reopened with growing, randomized delays. By default, Hueify keeps
trying until it connects, you stop it or the bridge rejects the key.

### Reload state after an outage

The bridge closes short gaps from a small buffer, but a longer outage loses events for
good. If you keep a local copy of the state, reload it whenever the connection is back:

```python
from hueify import ConnectionStatus


@hue.events.on_connection_change
async def on_connection(status: ConnectionStatus) -> None:
    if status.connected:
        await resync()
```

### Limit and observe retries

```python
from hueify import Hue, ReconnectPolicy, RetryEvent

hue = Hue(reconnect=ReconnectPolicy(max_retries=3))


@hue.events.on_retry
async def report_retry(event: RetryEvent) -> None:
    print(event)  # SSE: retrying 1/3 in 4.2s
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

[Entertainment](entertainment.md) handshakes report their retries to the same handler.
They retry immediately, so their delay is zero, and they count attempts per `phase`:
`cookie`, `server_hello` or `server_finished`.

Retry events come from Hueify and not from the bridge, so `hue.watch()` doesn't report
them. Handlers run in the background without delaying the retry. Each one gets its retries
in order; if it falls more than 16 behind, the oldest are dropped. `hue.close()` cancels them.

### Quiet streams

The bridge sends nothing while nothing changes, so silence says little about the
connection. After 90 quiet seconds, Hueify reopens the stream immediately. This is not
a failure: it triggers no retry event and uses no retry, but connection handlers see the
stream close and open.

`ReconnectPolicy(read_timeout_seconds=…)` changes the interval. A higher value means
fewer reconnects but later detection of dead connections. `connect_timeout_seconds`
defaults to 10. Delays and timeouts must be positive.

## Order and backpressure

Iterators and callbacks both see events in the order they arrive, independently of each
other. Each side holds up to 256 events, or what you pass as `Hue(event_queue_size=512)`.

**Iterators** have a buffer each, for matching events only. One that falls too far behind
drains its buffer and raises `EventOverflowError`. Read the current state before you
start a new one.

**Callbacks** share one queue. All callbacks for one event finish before the next event
begins. If the queue is full, Hueify logs it and stops reading from the bridge, which then
holds up iterators too. The queue survives reconnects: connection handlers run after the
events from before the outage, so they can safely reload state.

A callback must therefore never wait for a later event or for a connection handler. Give
long work its own task, so that the next event can end it:

```python
show: asyncio.Task[None] | None = None


@hue.buttons.on_change
async def toggle_show(event: ButtonEvent) -> None:
    global show
    if event.button is None or event.button.last_event != "short_release":
        return
    if show is None or show.done():
        show = asyncio.create_task(run_show())
    else:
        show.cancel()
```

## Stop and restart

`await hue.events.stop()` cancels running handlers, discards waiting events and waits for
cleanup. Connection handlers hear about the disconnect meanwhile and have five seconds to
return. If you call `start()` during the cleanup, the new connection opens right after it.

Called from an event or connection handler, it only requests the stop and returns
at once. Return from the handler soon after; it may be cancelled at its next `await`.

Runnable scripts: [live_state.py](../../examples/live_state.py) and
[server_sent_events.py](../../examples/server_sent_events.py).
