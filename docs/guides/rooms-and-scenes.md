# Rooms, zones and scenes

A room groups devices, a zone groups lights, and a scene belongs to either.
Both group types implement the [shared commands](lights.md#commands).

## Look inside a room

```python
office = await hue.rooms.by_name("Office")
for light in await office.lights.read_all():
    print(light.name, light.is_on)
for scene in await office.scenes.list():
    print(scene.name)

desk = await office.lights.by_name("Desk")
await desk.on(brightness=60)
state = await office.read()
print(state.is_on, state.brightness)
```

Use `hue.zones` the same way. Scoped selections check membership, so an identical
name in another room cannot select the wrong light or scene. You can also use
`await hue.lights.by_name("Desk", room="Office")`.

## Play a scene

```python
await office.activate_scene("Focus", fade=2)
relax = await office.scenes.by_name("Relax")
await relax.activate(brightness=40, fade=2)
await relax.activate(dynamic=True)
```

Use `hue.scenes.by_id(scene_id)` to bind a known scene. Schedule-based scenes
live in `hue.smart_scenes` and support `activate()` and `deactivate()`.

## Group requests

```python
await office.on(brightness=70)
await office.dim(10)
await office.off(fade=3)
```

A discovered group retains its grouped-light ID. Each of these writes addresses
the group once. Binding a room with `by_id()` defers resolving its service to
the first command. `read()` refreshes the group and its service. After deleting
and recreating a room, discover it again. A group with no lighting service
raises `UnsupportedCapabilityError` on control. `read_all()` joins two collections
and reports missing state as `None`.

## Create, change and delete

Use `hue.clip.rooms`, `hue.clip.zones` and `hue.clip.scenes` for native create,
update and delete requests. `hue.clip.rooms.apply(id, LightUpdate(...))` sends a
custom light update to the group. Check each response with `raise_for_errors()`.
See [creating a smart scene](../clip-v2-coverage.md#creating-a-smart-scene).

Runnable examples include [rooms_and_zones.py](../../examples/rooms_and_zones.py)
and [scenes.py](../../examples/scenes.py).
