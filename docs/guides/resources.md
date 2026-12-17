# Resources

`Hue` groups common resources into collections. A collection finds resources
and returns handles. Each handle addresses one resource by its ID.

| Call | Result |
| --- | --- |
| `await hue.lights.list()` | A handle for every light |
| `await hue.lights.read_all()` | The state of every light, in one request |
| `await hue.lights.by_name("Desk")` | One handle; case and surrounding spaces don't matter |
| `hue.lights.by_id(light_id)` | A handle for a UUID or UUID string, without a request |
| `await desk.read()` | The current state |
| `desk.watch()`, `hue.lights.watch()` | [Changes](events.md) of one light or all lights |

`by_name()` never guesses. An unknown name raises `ResourceNotFoundError` and lists the known
names. A name that exists twice raises `AmbiguousResourceError` with the IDs in
`error.candidates`. Narrow the search with `by_name("Desk", room="Office")`, or keep the ID.

A handle keeps the name it was found under. Handles of the same resource are equal, so you
can put them in a set or use them as dictionary keys.

## Collections

| Collection | Handle | `read()` returns |
| --- | --- | --- |
| `lights` | `Light` | `LightState` |
| `rooms`, `zones` | `Room`, `Zone` | `GroupState` |
| [`groups`](rooms-and-scenes.md#work-with-rooms-and-zones-together) | `Room` or `Zone` | `GroupState` |
| `scenes`, `smart_scenes` | `Scene`, `SmartScene` | `Scene`, `SmartScene` from `hueify.clip.models` |
| `devices` | `Device` | `Device` |
| `motion_sensors` | `MotionSensor` | `Motion`, with `detected` |
| `temperature_sensors` | `TemperatureSensor` | `Temperature`, with `celsius` |
| `light_level_sensors` | `LightLevelSensor` | `LightLevel`, with `lux` |
| `buttons` | `Button` | `Button` |
| `entertainment` | `EntertainmentArea` | `EntertainmentConfiguration` |

Everything but lights and groups returns the model of the bridge from `hueify.clip.models`.

Only `hue.groups.by_id()` requires `await`, since it looks up whether the ID
belongs to a room or a zone.

## Sensors, buttons and devices

Sensors and buttons have no name of their own. They go by the device they belong to:

```python
hall = await hue.motion_sensors.by_name("Hall sensor")
await hall.set_sensitivity(1)
await hall.disable()

for temperature in await hue.temperature_sensors.read_all():
    print(temperature.celsius)

dimmer_up = await hue.buttons.by_name("Hall switch", control=2)
```

A switch has several buttons under one name. `control` picks one by its position, counted
from 1. `read_all()` skips the device names and saves a request. `set_sensitivity()` takes
a level from 0 to the `sensitivity_max` that the sensor reports.

`hue.devices` lists the physical products, including the bridge itself.

```python
device = await hue.devices.by_name("Desk")
await device.identify()
await device.rename("Workbench")
```

## Errors

Handles and collections raise a subclass of `HueifyError`:

| Error | Cause |
| --- | --- |
| `BridgeError` | The bridge refused; its messages are in `error.errors` |
| `PartialFailureError` | A `BridgeError` where part of the request worked; see `error.data` |
| `ResourceNotFoundError`, `AmbiguousResourceError` | No such name or ID, or too many |
| `AuthenticationError` | The application key was rejected |
| `BridgeConnectionError` | The bridge could not be reached |
| `UnsupportedCapabilityError` | The target can't do this, such as a room without lights |

For HTTP failures, the original `httpx2` exception is in `error.__cause__`.
Invalid values such as a negative brightness raise `ValueError`.

## Beyond the handles

`hue.clip` covers all resource types with typed requests and `hue.raw` takes plain JSON. Both
return the answer of the bridge as it is and leave the error check to you:

```python
from hueify.clip.models import DimmingState, LightUpdate

desk = await hue.lights.by_name("Desk")
response = await hue.clip.lights.update(
    desk.id, LightUpdate(dimming=DimmingState(brightness=50))
)
response.raise_for_errors()
payload = await hue.raw.get(f"light/{desk.id}")
```

See [CLIP v2 coverage](../clip-v2-coverage.md).

Runnable scripts: [find_resources.py](../../examples/find_resources.py),
[sensors_and_devices.py](../../examples/sensors_and_devices.py) and
[raw_api.py](../../examples/raw_api.py).
