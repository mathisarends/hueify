# Entertainment streaming

A normal command is an HTTPS request the bridge queues, which is too slow for music, games
or video. An entertainment area takes another path: Hueify sends colors over encrypted UDP
(DTLS), and the bridge passes them to the lamps about 25 times per second.

## Before you start

1. Install the extra: `pip install "hueify[entertainment]"`
2. Set `HUE_CLIENT_KEY`, which the [setup](setup.md#get-your-keys) prints.
3. Create an entertainment area in the Hue app. It stores where your lamps are.

Finding and inspecting areas works without the extra:

```python
area = await hue.entertainment.by_name("TV")
state = await area.read()

[(channel.channel_id, channel.position.x) for channel in state.channels]
print(state.is_streaming)
```

A channel's `position` places it in a cube around the viewer, with `x`, `y` and `z` from -1 to 1.

## Send colors

Opening a stream takes over the area, and leaving the block gives it back:

```python
async with area.stream() as stream:
    stream.set_all("#ff8800")
    await asyncio.sleep(2)
    stream.set(channel_id=0, color="blue", brightness_fraction=0.4)
    await asyncio.sleep(2)
```

`set` and `set_all` don't send anything themselves. They change the next frame, and a
separate loop sends the current frame 50 times per second. So you can write colors whenever
they are ready. If nothing new arrives, the last frame is repeated, which also keeps the
area alive.

Brightness is `brightness_fraction` from 0 to 1 here, not percent as in the light commands.

## Let a source paint the frames

For animations, give `run` an object with a `render` method or a plain function. It paints
every frame right before it is sent:

```python
import math

from hueify import Frame, Tick


class Pulse:
    def render(self, frame: Frame, tick: Tick) -> None:
        frame.set_all("#ffffff", brightness_fraction=abs(math.sin(tick.elapsed)))


async with area.stream() as stream:
    await stream.run(Pulse())
```

- `render` runs on the sending clock, so it must not block or await.
- A source that needs a connection or audio device reads it in its own background task.
  `render` then uses the latest state.
- `run` returns when the stream stops and raises whatever stopped it, including errors from
  your source.
- One source paints at a time. Cancel its `run` before you start the next one.
- `set_all` still works while a source runs, until the source paints over it.

A source manages its own lifetime:

```python
async with SpotifySource(...) as source, area.stream() as stream:
    await stream.run(source)
```

## Limits

| Limit | Detail |
| --- | --- |
| One app at a time | Opening fails while another app owns the area |
| About 25 updates per second | Sending faster than the default `rate` of 50 gains nothing; the maximum is 60 |
| 20 channels | The protocol maximum per area |
| No normal commands | Lamps in a streaming area ignore light commands until the stream ends |

## Notice when a stream stops

If the bridge drops the stream or a source fails, the next `set` or `set_all` raises an
`EntertainmentError`. During a pause between colors, `await stream.wait_closed()` raises the
reason as soon as it happens. It is also in `stream.error`, and `stream.stats` reports sent
frames, late frames and the rate. Both stay available after closing.

That covers failures the connection reports. UDP has no receipts, so frames can also go out
while the bridge ignores them, for example after another app took over the area. Three
sources tell you different things:

| Source | Tells you |
| --- | --- |
| `stream.sending` | Hueify is sending frames, not that the bridge applies them |
| `stream.area` | The configuration from just before the start, so its status is outdated |
| `await area.read()`, `area.watch()` | What the bridge says now: `status` and `active_streamer` |

To notice a takeover, remember the streamer after opening and follow the area in a
separate task:

```python
async def report_loss() -> None:
    async with area.watch() as changes:
        ours = (await area.read()).active_streamer
        async for change in changes:
            if change.is_streaming is False:
                print("The bridge ended the stream.")
            elif change.active_streamer not in (None, ours):
                print("Another app took over.")


async with area.stream() as stream:
    watching = asyncio.create_task(report_loss())
    try:
        await stream.run(Pulse())
    finally:
        watching.cancel()
```

Events carry only what changed, so `None` says nothing about the status or the streamer.
After a [connection loss](events.md#reload-state-after-an-outage), read the area again.

## Close and reopen

Closing asks the bridge to release the area. If that fails, `close()` or leaving the block
raises the error. Keep the `Hue` client open and retry with `await stream.close()`. Once
the area is released, further calls do nothing.

`await hue.close()` closes every open stream first. It tries each release once and raises a
failure after everything else is closed, so retry before you close the client.

If the bridge doesn't answer when a stream starts, Hueify checks who is streaming and
releases the area only if it is this application. If the bridge doesn't say, the error
carries a note, and `close()` raises until the question is settled.

After a failure, `await stream.open()` releases the old session and starts a new one with
fresh statistics.

Runnable script: [entertainment_stream.py](../../examples/entertainment_stream.py).
