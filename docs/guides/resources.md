# Resources

`Hue` gives you typed handles. A handle stores an ID and any name discovered
during lookup. All network operations are explicit.

| Call | Result |
| --- | --- |
| `await hue.lights.list()` | Handles with IDs and discovered names |
| `await hue.lights.read_all()` | Current snapshots in one request |
| `await hue.lights.by_name("Desk")` | One handle, with case and surrounding whitespace ignored |
| `hue.lights.by_id(light_id)` | Local handle for a UUID or UUID string, with `name=None` |
| `await desk.read()` | Fresh snapshot |
| `desk.watch()` | Typed iterator of partial changes, subscribed on first iteration |

`by_name()` never guesses. Unknown names raise `ResourceNotFoundError`.
Duplicates raise `AmbiguousResourceError`, with UUIDs in `error.candidates`.
Use a room name to narrow the search or choose a known ID. An existing handle
keeps the name it had when discovered. Discover again to see a changed name.

## Collections

| Collection | Handle | State |
| --- | --- | --- |
| `lights` | `Light` | `LightState` |
| `rooms`, `zones` | `Room`, `Zone` | `GroupState` |
| `scenes`, `smart_scenes` | `Scene`, `SmartScene` | Native scene models |
| `devices` | `Device` | Native device model |
| `motions`, `temperatures`, `light_levels` | `MotionSensor`, `TemperatureSensor`, `LightLevelSensor` | Native sensor models with `detected`, `celsius` or `lux` |
| `buttons` | `Button` | Native button model |
| `entertainment` | `EntertainmentArea` | Native entertainment configuration |

## Devices and sensors

```python
sensor = await hue.motions.by_name("Hall sensor")
await sensor.enable()
await sensor.set_sensitivity(1)
for temperature in await hue.temperatures.read_all():
    print(temperature.celsius)
device = await hue.devices.by_name("Desk")
await device.identify()
await device.rename("Workbench")
```

Sensor and button handles take names from their owning devices. Discovery
joins the device list in one additional request. Multiple buttons on a device
can share its name, so use their IDs. Reading all sensor states skips the
device lookup. Motion, temperature and light level sensors support
`enable()` and `disable()`.

## Native CLIP and raw JSON

```python
from hueify.models import DimmingState, LightUpdate

desk = await hue.lights.by_name("Desk")
response = await hue.clip.lights.update(
    desk.id, LightUpdate(dimming=DimmingState(brightness=50))
)
response.raise_for_errors()

inventory = await hue.clip.resources.list()
inventory.raise_for_errors()
payload = await hue.raw.get(f"light/{desk.id}")
```

The [native client](../clip-v2-coverage.md) covers the full resource inventory.
Native snapshots are Pydantic models. Use `model_dump(mode="json")` to retain
firmware extensions. Native request models validate fields before writes.

`hue.raw.get()` targets the resource root. Pass relative CLIP resource paths to
`get`, `post`, `put` and `delete`. Writes take a mapping and keep explicit JSON
nulls, e.g. `await hue.raw.put(f"light/{desk.id}", {"future_setting": None})`.
Raw responses are JSON dictionaries including any errors.

## Errors

Handle commands return `None` on acceptance. `BridgeError.errors` preserves
CLIP errors. A partial response raises `PartialFailureError` with both `data`
and `errors`. Inspect the results before retrying. HTTP 401/403 raise
`AuthenticationError`, HTTP 404 raises `ResourceNotFoundError`, other HTTP
failure statuses raise `BridgeError` and transport errors raise
`BridgeConnectionError`. The original HTTP exception is available as
`__cause__`. Native and raw calls keep their HTTP exceptions and envelopes.
Invalid input can raise `ValueError` or a Pydantic validation error locally.

See [find_resources.py](../../examples/find_resources.py),
[raw_api.py](../../examples/raw_api.py) and [sensor events](events.md).
