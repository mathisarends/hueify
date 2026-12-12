# Resources

Everything on the bridge is a resource with an ID: lights, rooms, devices, sensors,
buttons. Each type has a namespace on the client, such as `hue.lights` or
`hue.motions`, and all of them read the same way. The
[coverage guide](../clip-v2-coverage.md#namespace-inventory) lists every namespace.

## Find a resource

```python
light = await hue.lights.find_by_name("Desk lamp")  # ignores case and surrounding space
light = await hue.lights.find_by_name("desklamp")   # close matches work too
light = await hue.lights.get_one(light.id)          # by ID
```

`find_by_name` prefers an exact match, then takes the closest similar name.

| Situation | Result |
| --- | --- |
| Nothing is similar enough | `ResourceNotFoundError`, listing the names that exist |
| Several resources match equally well | `AmbiguousResourceError`, listing their IDs |
| You want exact names only | Pass `fuzzy=False` |
| Resources without a name | Skipped |

## Read state

```python
light.name          # str
light.is_on         # bool | None
light.brightness    # float | None, percent
light.mirek         # int | None
light.xy            # ColorXY | None
light.on.on         # the bridge's own field is still there
```

Lights and grouped lights offer these shortcuts next to the original CLIP v2 fields.

A resource is a snapshot. Hueify caches nothing and polls nothing, so read again for
the current state or follow changes with [events](events.md).

All models are Pydantic models. Fields from newer bridge firmware are kept, and
`model_dump(mode="json")` gives you the complete JSON back.

## Handle bridge errors

`get_one()` and `find_by_name()` return the resource itself. They raise `BridgeError`
when the bridge reports any error, even next to valid data; the original entries are
in `exception.errors`. An empty result raises `ResourceNotFoundError`.

`list()`, `get()` and all writes return the bridge's answer and leave error handling
to you:

```python
response = await hue.lights.list()  # HueApiResponse[Light]

print(response.errors, response.data)
```

An HTTP error status raises `httpx2.HTTPStatusError` everywhere.

## Sensors and devices

```python
for sensor in (await hue.temperatures.list()).data:
    print(sensor.celsius)

for sensor in (await hue.light_levels.list()).data:
    print(sensor.lux)

motion = (await hue.motions.list()).data[0]
await hue.motions.set_sensitivity(motion.id, 1)
await hue.motions.disable(motion.id)
```

A resource points to related ones by reference. Follow one with `hue.resources`:

```python
light = await hue.lights.find_by_name("Desk lamp")
device = await hue.resources.get_one(light.owner)

await hue.devices.rename(device.id, "Reading lamp")
await hue.devices.identify(device.id)
```

`hue.resources.list()` returns everything on the bridge in one typed response.

## Change several fields at once

Every writable namespace has an `update()` that takes a typed request model:

```python
from hueify import LightUpdate
from hueify.models import BehaviorInstanceUpdate, DimmingState

await hue.lights.update(light.id, LightUpdate(dimming=DimmingState(brightness=50)))
await hue.behavior_instances.update(instance_id, BehaviorInstanceUpdate(enabled=False))
```

Request models reject unknown fields, so a typo like `LightUpdate(brightness=50)`
fails before anything is sent. `create` and `delete` exist only where the public
specification documents them.

## Send raw JSON

For a field Hueify doesn't know yet, use a raw namespace. It accepts dictionaries and
keeps explicit `None` values as JSON nulls:

```python
await hue.resources.of("light").update(light.id, {"future_setting": None})
```

The bridge decides whether it supports the request. If it doesn't, you get its HTTP
error or Hue error response.

Runnable scripts: [find_resources.py](../../examples/find_resources.py),
[sensors_and_devices.py](../../examples/sensors_and_devices.py),
[resource_inventory.py](../../examples/resource_inventory.py) and
[raw_api.py](../../examples/raw_api.py).
