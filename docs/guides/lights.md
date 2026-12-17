# Lights

Find the light once and keep the handle. It stores the ID and the name, never the state:
every read asks the bridge, and every command raises if the bridge reports an error.

```python
from hueify import Color, Hue

async with Hue() as hue:
    desk = await hue.lights.by_name("Desk")
    await desk.on(brightness=65, color=Color.from_kelvin(2700), fade=2)
    state = await desk.read()
    print(state.is_on, state.brightness, state.color)
```

## Commands

Lights, [rooms and zones](rooms-and-scenes.md) share these commands. The common type is
`LightControl`.

| Command | Effect |
| --- | --- |
| `on(brightness=60, color=warm, fade=2)` | Switch on and apply the settings in one request |
| `set(brightness=30)`, `set(color=warm, fade=2)` | Change settings, leave the power as it is |
| `off(fade=1)` | Switch off |
| `toggle()` | Read the power state, then switch to the opposite |
| `dim(10)`, `brighten(15)` | Change the brightness by percentage points |
| `warmer()`, `cooler()` | Shift white light by 50 mirek, or the amount you pass |
| `identify()` | Breathe once |
| `signal("on_off", duration=5)` | Blink, then return to the previous state |

- Brightness is a percentage from 0 to 100. `set(brightness=0)` sends a literal zero; use
  `off()` to switch off.
- `fade` and `duration` take seconds or a `datetime.timedelta`.
- A fade runs on the bridge. A read right after the command can show a value in between.
- `signal` also takes `on_off_color` with one color and `alternating` with two:
  `signal("alternating", duration=5, colors=["red", "blue"])`. `signal("no_signal")` ends it.

## Colors

```python
warm = Color.from_kelvin(2700)
sunset = Color.from_hex("#ff8800")
blue = Color.from_rgb(0, 128, 255)
orange = Color.from_name("orange")
custom = Color.from_xy(0.5, 0.4)
```

You can also pass a name, a hex string or an RGB tuple directly, as in
`await desk.on(color="orange")`. RGB channels are integers from 0 to 255.
The names are in `hueify.color.NAMED_COLORS`.

A `Color` is what a light shows: its CIE coordinate in `xy`, and `kelvin` if it is white. It
converts to `rgb`, `hex` and `mirek`. It carries no brightness, so dark RGB values keep their
hue and lose their darkness.

White light between 2000 and 6500 kelvin fits the range of the bridge; other values are sent
as the nearest limit. The bridge stores mirek, so a read can differ by a few kelvin.

## State and capabilities

```python
for state in await hue.lights.read_all():
    print(state.name, state.is_on, state.brightness)

state = await desk.read(include_reachability=True)
if state.reachable and state.capabilities.supports_color:
    await desk.on(color=orange)
```

`read_all()` takes one request for all lights. `reachable` stays `None` unless you ask for
it, because it costs a second request.

## Effects and gradients

Only a single light has these:

| Command | Effect |
| --- | --- |
| `effect("candle", speed=0.4, color=warm)` | Run an effect until you stop it |
| `stop_effect()` | Back to plain light |
| `timed_effect("sunrise", duration=timedelta(minutes=20))` | Run an effect that ends by itself |
| `stop_timed_effect()` | End it early |
| `gradient(["red", "gold"])` | Spread two to five colors along a strip |
| `set_powerup("last_on_state")` | Choose what happens when the power comes back |

`speed` runs from 0 to 1. `state.capabilities` says whether a light supports effects or
gradients. The names of its effects are in the [native model](../clip-v2-coverage.md):

```python
response = await hue.clip.lights.get(desk.id)
response.raise_for_errors()
print(response.data[0].effects_v2)
```

Runnable scripts: [colors.py](../../examples/colors.py) and
[lights_control.py](../../examples/lights_control.py).
