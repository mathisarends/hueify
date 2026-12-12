# Lights

`hue.lights`, `hue.rooms`, `hue.zones` and `hue.grouped_lights` understand the same
commands. A room or zone switches as a group instead of lamp by lamp.

## Commands

| Command | Effect |
| --- | --- |
| `turn_on(id, brightness=…, kelvin=…)` | Switch on, optionally with a brightness and white tone |
| `turn_off(id)` | Switch off |
| `toggle(id)` | Read the current state and flip it |
| `is_on(id)` | `True` if the light or group is on |
| `set_brightness(id, 65)` | Brightness in percent; `0` switches off |
| `brighten(id, by=10)` / `dim(id, by=10)` | Relative step, applied by the bridge |
| `set_hex(id, "#ff8800")` | Color from a hex string, `#rgb` or `#rrggbb` |
| `set_rgb(id, red=0, green=128, blue=255)` | Color from three 0-255 channels |
| `set_color_temperature(id, 2700)` | White tone in kelvin |
| `warmer(id, by=50)` / `cooler(id, by=50)` | Relative white tone step in mirek |
| `stop_dimming(id)` / `stop_color_temperature(id)` | Stop a running change |
| `signal(id, "on_off", duration=5)` | Blink for a while |
| `identify(id)` | Let the lamp breathe so you can tell which one it is |
| `set_state(id, …)` | Send exactly the given fields and nothing else |

Setting a brightness or color also switches the light on. Relative steps, signals
and `set_state` don't:

```python
await hue.lights.set_state(desk.id, brightness=30)       # dim without switching on
await hue.lights.set_state(desk.id, on=True, mirek=370)  # raw mirek instead of kelvin
```

Every command returns the bridge's answer as `HueApiResponse[ResourceIdentifier]`.

## Colors

```python
await hue.lights.set_hex(desk.id, "#ff8800")  # or "#f80"
await hue.lights.set_rgb(desk.id, red=0, green=128, blue=255)
await hue.lights.set_color_temperature(desk.id, 2700)
```

All three accept `brightness` and `transition`. Kelvin values are clamped to the
2000-6500 K range Hue lamps support. `set_hex` accepts hex strings only, so
`set_hex(id, "warm white")` raises an error.

For colors in other formats, convert them with `to_xy`. It accepts a hex string, a
name from `NAMED_COLORS`, an RGB tuple or a `ColorXY`:

```python
from hueify import ColorXY
from hueify.color import to_xy

await hue.lights.set_state(desk.id, on=True, color=to_xy("warm white"))
await hue.lights.set_state(desk.id, on=True, color=ColorXY(x=0.5, y=0.4))
```

`hueify.color` also exports the other conversions, such as `hex_to_rgb`, `xy_to_hex`
and `kelvin_to_mirek`.

## Transitions

Pass `transition` in seconds or as a `timedelta`, and the bridge runs the fade:

```python
from datetime import timedelta

await hue.lights.turn_off(desk.id, transition=3)
await hue.lights.set_brightness(desk.id, 100, transition=timedelta(seconds=10))
```

The power, brightness and color commands and `set_state` accept it. Relative steps
do not.

## Effects, gradients and power-up

These work on single lights. What a lamp supports depends on its reported
capabilities.

```python
await hue.lights.set_effect(desk.id, "candle", speed=0.4)
await hue.lights.stop_effect(desk.id)

await hue.lights.set_timed_effect(desk.id, "sunrise", duration=timedelta(minutes=20))
await hue.lights.stop_timed_effect(desk.id)

await hue.lights.set_gradient(desk.id, [to_xy("red"), to_xy("gold")])  # 2 to 5 colors

await hue.lights.set_powerup_preset(desk.id, "last_on_state")
```

Starting an effect or gradient switches the light on; stopping one does not.
`set_powerup_preset()` configures what happens after a power cut and leaves the
light's current state alone.

Runnable scripts: [lights_control.py](../../examples/lights_control.py),
[colors.py](../../examples/colors.py) and
[transitions.py](../../examples/transitions.py).
