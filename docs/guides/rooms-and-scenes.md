# Rooms, zones and scenes

A room groups devices, a zone groups individual lights, and a scene belongs to
either. `hue.rooms` and `hue.zones` work the same way and accept all
[light commands](lights.md#commands).

## Look inside a room

```python
office = await hue.rooms.find_by_name("Office")

for light in await hue.rooms.lights(office.id):
    print(light.name, light.is_on)

for scene in await hue.rooms.scenes(office.id):
    print(scene.name)

state = await hue.rooms.grouped_light(office.id)  # combined state of all its lights
print(state.is_on, state.brightness)
```

## Play a scene

Scene names often repeat between rooms. Pass `group_id` to search one room or zone:

```python
relax = await hue.scenes.find_by_name("Relax", group_id=office.id)

await hue.scenes.activate(relax.id, brightness=40, transition=2)
await hue.scenes.activate(relax.id, dynamic=True)  # cycle through the palette
```

Use `hue.scenes.recall(id, SceneRecallRequest(...))` for the full recall payload.

## Create, change and delete

Rooms, zones and scenes offer `create`, `update` and `delete` with typed request
models. `hue.rooms.apply(id, LightUpdate(...))` sends a custom light update to the
whole group.

Smart scenes, which follow a schedule, live in `hue.smart_scenes`. See
[creating a smart scene](../clip-v2-coverage.md#creating-a-smart-scene).

## Send many commands to one group

Each room or zone command first looks up the group's light service. For frequent
commands, look it up once:

```python
service_id = await hue.rooms.grouped_light_id(office.id)

await hue.grouped_lights.turn_on(service_id, brightness=70)
await hue.grouped_lights.set_hex(service_id, "#ff8800")
```

Each of these writes is now a single request. If the room is deleted and recreated,
look the service up again.

Runnable scripts: [rooms_and_zones.py](../../examples/rooms_and_zones.py) and
[scenes.py](../../examples/scenes.py).
