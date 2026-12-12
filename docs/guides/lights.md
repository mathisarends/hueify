# Lights

Find the light once. The handle keeps its identity. Each read asks the bridge
for current state and every command checks the response for errors.

```python
from hueify import Color, Hue

async with Hue() as hue:
    desk = await hue.lights.by_name("Desk")
    await desk.on(brightness=65, color=Color.kelvin(2700), fade=2)
    state = await desk.read()
    print(state.is_on, state.brightness, state.color)
```

A fade runs on the bridge. Awaiting a command waits for the response, so a read
immediately afterwards may still show an intermediate state.

## Commands

Lights, [rooms and zones](rooms-and-scenes.md) implement `LightControl`.

| Operation | Effect |
| --- | --- |
| `await desk.on(brightness=60, color=warm, fade=2)` | Switch on and apply optional settings in one write |
| `await desk.off(fade=1)` | Switch off |
| `await desk.toggle()` | Read fresh power and invert it |
| `await desk.set(brightness=30)` | Send brightness without a power field |
| `await desk.set(color=warm, fade=2)` | Set a color without a power field |
| `await desk.dim(10)`, `await desk.brighten(15)` | Request a relative brightness change in percentage points |
| `await desk.warmer()`, `await desk.cooler()` | Request a relative white point change in mirek, default 50 |
| `await desk.identify()` | Ask the target to breathe briefly |

Brightness is a percentage from 0 to 100. Use `off()` to explicitly switch off.
`set(brightness=0)` sends a literal zero. `set()` requires brightness or color.
Pass a nonnegative number of seconds or a `datetime.timedelta` as `fade` to
`on`, `off`, `toggle` and `set`.

## Colors

```python
warm = Color.kelvin(2700)
sunset = Color.hex("#ff8800")
blue = Color.rgb(0, 128, 255)
orange = Color.named("orange")
custom = Color.xy(0.5, 0.4)
```

RGB, hex and named colors are converted to CIE xy. The names come from
`hueify.color.NAMED_COLORS`. Kelvin is converted to the native mirek range
153–500 for writes. The reciprocal is rounded, so a read can differ by a few
kelvin. The conversion helpers in `hueify.color` remain available separately.

## State and capabilities

```python
for state in await hue.lights.read_all():
    print(state.name, state.is_on, state.brightness)

state = await desk.read(include_reachability=True)
print(state.reachable)
if state.capabilities.supports_color:
    await desk.on(color=orange)
```

`read_all()` takes one request. Reachability defaults to `None`. Opt in to
an extra Zigbee connectivity lookup by owner for an individual light. A missing
status remains unknown. `await desk.capabilities()` reports brightness, color,
temperature, effects and gradient support from a fresh snapshot.

## Effects, gradients and power-up

```python
from datetime import timedelta
from hueify.color import to_xy

await desk.effect("candle", speed=0.4)
await desk.stop_effect()

lights = hue.clip.lights
response = await lights.set_gradient(desk.id, [to_xy("red"), to_xy("gold")])
response.raise_for_errors()
response = await lights.set_timed_effect(desk.id, "sunrise", duration=timedelta(minutes=20))
response.raise_for_errors()
response = await lights.set_powerup_preset(desk.id, "last_on_state")
response.raise_for_errors()
```

Effects use `effects_v2` and depend on lamp capabilities. The native
[CLIP API](../clip-v2-coverage.md) also offers signaling, stopping relative
changes and full typed request models.

Try [colors.py](../../examples/colors.py) or [lights_control.py](../../examples/lights_control.py).
