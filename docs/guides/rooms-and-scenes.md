# Rooms, zones and scenes

A room holds devices and a zone holds lights. Both take the same
[commands as a light](lights.md#commands) and reach all their lights with one request:

```python
office = await hue.rooms.by_name("Office")
await office.on(brightness=70)
await office.dim(10)
await office.off(fade=3)
```

Use `hue.zones` the same way.

## Look inside

```python
state = await office.read()
print(state.is_on, state.brightness)

for light in await office.lights.read_all():
    print(light.name, light.is_on)
for scene in await office.scenes.list():
    print(scene.name)

desk = await office.lights.by_name("Desk")
```

`office.lights` and `office.scenes` contain only what belongs to the room, so the same name
in another room doesn't get in the way.

## Play a scene

```python
await office.activate_scene("Focus", fade=2)

relax = await office.scenes.by_name("Relax")
await relax.activate(brightness=40, fade=2)
await relax.activate(dynamic=True)
```

`dynamic=True` lets the colors move. Scenes with a schedule are in `hue.smart_scenes` and
have `activate()` and `deactivate()`.

## Follow a room

`office.lights.watch()` follows the lights present when iteration starts. If the
membership changes, start a new iterator. `office.watch()` reports changes to the
room itself, including membership and name changes. See [events](events.md).

## Good to know

- `hue.rooms.by_id(room_id)` needs one extra request before the first command, to find the
  light service of the room. A room from `by_name()` or `list()` knows it already.
- For an empty room or zone, `read()` and `read_all()` return a `GroupState` with
  the ID and name. Its light fields are `None`. Light commands raise
  `UnsupportedCapabilityError`.
- If you delete a room in the Hue app and create it again, look it up again.

Create, change and delete rooms, zones and scenes with the
[native endpoints](../clip-v2-coverage.md), such as `hue.clip.rooms.create(...)`.

Runnable scripts: [rooms_and_zones.py](../../examples/rooms_and_zones.py) and
[scenes.py](../../examples/scenes.py).
