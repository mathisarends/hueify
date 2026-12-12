# Events

The bridge reports changes the moment they happen, no matter who caused them. Register
handlers, then start the stream:

```python
import asyncio

from hueify import Hueify
from hueify.models import HueEvent, LightEvent, ResourceType

async with Hueify() as hue:

    @hue.on(ResourceType.LIGHT)
    async def on_light(event: LightEvent) -> None:
        print(event.id, event.is_on, event.brightness)

    @hue.on("*")
    async def on_any(event: HueEvent) -> None:
        print(event.type, event.id)

    await hue.start_stream()
    await asyncio.Event().wait()
```

`hue.off(resource_type, handler)` removes a handler, and `hue.stop_stream()` ends the
stream. Leaving the context manager also ends it.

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
@hue.on(ResourceType.LIGHT)
async def on_light(event: LightEvent) -> None:
    if event.operation == "delete":
        print("Removed light:", event.id)
```

Types that Hueify doesn't know yet arrive as `HueEvent` with all their fields. A
malformed event is logged and skipped; the valid ones next to it still arrive.

## Wait for the connection

`await hue.start_stream()` returns right away and connects in the background. Pass a
timeout to wait for the first connection:

```python
await hue.start_stream(timeout_seconds=5)
```

- A rejected application key stops the stream and raises `StreamAuthenticationError`.
- On timeout, the call raises the latest connection error or `TimeoutError`. Remaining
  retries continue in the background.

To wait for a later reconnect, use `await hue.events.wait_connected(timeout_seconds=5)`.
It returns `False` on timeout.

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


@hue.on_connection_change
async def on_connection(status: ConnectionStatus) -> None:
    if status.connected:
        await resync()
```

### Limit and observe retries

```python
from hueify import Hueify, ReconnectPolicy, RetryEvent, StreamEvent

hue = Hueify(reconnect=ReconnectPolicy(max_retries=3))


@hue.on(StreamEvent.RETRY)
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

Retry events are local notifications; a `"*"` handler does not receive them. Handlers
run in the background without delaying the retry, and `hue.close()` cancels them.

### Quiet streams

The bridge sends nothing while nothing changes, so silence says little about the
connection. After 90 quiet seconds, Hueify reopens the stream immediately. This is not
a failure: it triggers no retry event and uses no retry, but connection handlers see the
stream close and open.

`ReconnectPolicy(read_timeout_seconds=…)` changes the interval. A higher value means
fewer reconnects but later detection of dead connections. `connect_timeout_seconds`
defaults to 10.

## Order and backpressure

Events are handled in the order they arrive. All handlers for one event finish before the
next event begins.

Up to 256 events wait in a queue; change this with `Hueify(event_queue_size=512)`. When it
is full, Hueify stops reading until there is space and logs it. No events are dropped.

The queue survives reconnects. After a reconnect, waiting events are handled before your
connection handlers run, so an old event cannot overwrite the state you just reloaded.

> [!WARNING]
> Don't wait for a connection handler inside an event handler. The connection handler
> runs only after the queued event handlers are done, so both would wait forever.
> Waiting for `hue.events.wait_connected()` is fine.

## Stop from inside a handler

`await hue.stop_stream()` cancels running handlers, discards waiting events and waits for
cleanup. Called from an event or connection handler, it only requests the stop and returns
at once. Return from the handler soon after; it may be cancelled at its next `await`.

Runnable scripts: [live_state.py](../../examples/live_state.py) and
[server_sent_events.py](../../examples/server_sent_events.py).
