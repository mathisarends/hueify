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

Stopping the stream ends the iteration. If the bridge connection fails and
retries run out, the iterator delivers queued events before raising the error.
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

## Wait for the connection

`await hue.events.start()` returns right away and connects in the background. Pass a
timeout to wait for the first connection:

```python
await hue.events.start(timeout_seconds=5)
```

- A rejected application key stops the stream and raises `StreamAuthenticationError`.
- On timeout, the call raises the latest connection error or `TimeoutError`. Remaining
  retries continue in the background.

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

Events are handled in the order they arrive. All handlers for one event finish before the
next event begins.

Up to 256 events wait in a queue. Change this with `Hue(event_queue_size=512)`. When it
is full, Hueify stops reading until there is space and logs it. Each iterator
also has a bounded buffer of this capacity. A slow iterator
drains its pending changes and raises `EventOverflowError` without blocking
other subscribers. Read current state again before starting a new iterator.

The queue survives reconnects. After a reconnect, waiting events are handled before your
connection handlers run, so a callback can reload state after processing queued
events. Iterators can still hold older buffered events.

> [!WARNING]
> Don't wait for a connection handler inside an event handler. The connection handler
> runs only after the queued event handlers are done, so both would wait forever.
> Waiting for `hue.events.wait_connected()` is fine.

## Stop and restart

`await hue.events.stop()` cancels running handlers, discards waiting events and waits for
cleanup. Connection handlers hear about the disconnect meanwhile and have five seconds to
return. If you call `start()` during the cleanup, the new connection opens right after it.

Called from an event or connection handler, it only requests the stop and returns
at once. Return from the handler soon after; it may be cancelled at its next `await`.

Runnable scripts: [live_state.py](../../examples/live_state.py) and
[server_sent_events.py](../../examples/server_sent_events.py).
