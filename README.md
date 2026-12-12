# Hueify

[![PyPI version](https://img.shields.io/pypi/v/hueify?style=for-the-badge&logo=pypi&logoColor=white&color=3776AB)](https://pypi.org/project/hueify/)
[![Python 3.13+](https://img.shields.io/badge/python-3.13%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![CI status](https://img.shields.io/github/actions/workflow/status/mathisarends/hueify/ci.yaml?branch=main&style=for-the-badge&logo=githubactions&logoColor=white&label=CI)](https://github.com/mathisarends/hueify/actions/workflows/ci.yaml)
[![License: MIT](https://img.shields.io/badge/license-MIT-22c55e?style=for-the-badge)](https://github.com/mathisarends/hueify/blob/main/LICENSE)

Control your Philips Hue lights from async Python. Find a lamp by name, turn on a
room with a single write or follow a motion sensor in real time.

## Get started

**1. Install Hueify**

The `Hue` client shown here is unreleased. Run this from a checkout to try it.

```bash
pip install .
```

For the latest published release, use `pip install hueify`.

**2. Connect your bridge**

The setup finds your bridge, asks you to press its link button and prints your keys:

```bash
python -c "from hueify.onboarding import setup; setup()"
```

Put the printed values in a `.env` file in the folder you run your script from:

```dotenv
HUE_BRIDGE_IP=192.168.1.10
HUE_APP_KEY=your-app-key
HUE_CLIENT_KEY=your-client-key
```

Only light shows need the client key, but save it now: the bridge won't show it again.

**3. Switch on a light**

Use the name from your Hue app.

```python
import asyncio

from hueify import Color, Hue


async def main() -> None:
    async with Hue() as hue:
        desk = await hue.lights.by_name("Desk")
        await desk.on(brightness=60, color=Color.from_kelvin(2700), fade=2)


asyncio.run(main())
```

## What you can do

The next snippets run inside the same `async with Hue() as hue` block.

### Find a light and read its state

```python
for state in await hue.lights.read_all():
    print(state.name, state.is_on, state.brightness)

desk = await hue.lights.by_name("Desk", room="Office")
await desk.set(brightness=30)
await desk.off(fade=2)
```

`on()` switches on and applies settings in one write. `set()` leaves power out
of the request. Commands raise on bridge errors. [All light commands](https://github.com/mathisarends/hueify/blob/main/docs/guides/lights.md).

### Control a room and play a scene

```python
office = await hue.rooms.by_name("Office")
await office.activate_scene("Focus")
desk = await office.lights.by_name("Desk")
await desk.on(color=Color.from_hex("#ff8800"))
await office.off(fade=5)
```

Names match exactly after trimming and case folding. For a known ID,
`hue.lights.by_id(light_id)` builds a handle locally. Use `await desk.read()`
for a fresh snapshot.

### React to motion

```python
hall = await hue.rooms.by_name("Hall")
motion = await hue.motion_sensors.by_name("Hall sensor")

async for event in motion.watch():
    if event.detected is True:
        await hall.on(brightness=30)
```

The first subscription opens a shared event stream. Subscribe to one device,
a collection or the whole bridge with `hue.watch()`.

### Access CLIP v2 and raw JSON

```python
response = await hue.clip.lights.get(desk.id)
response.raise_for_errors()
payload = await hue.raw.get(f"light/{desk.id}")
```

`hue.clip` has a typed endpoint for every resource type of the bridge, also for
those without a handle. [All endpoints](https://github.com/mathisarends/hueify/blob/main/docs/clip-v2-coverage.md).

### Stream a light show

Run `pip install ".[entertainment]"` in the checkout and configure an area in the Hue app.

```python
area = await hue.entertainment.by_name("TV")
async with area.stream() as stream:
    for color in ("#ff0000", "#00ff00", "#0000ff"):
        stream.set_all(color)
        await asyncio.sleep(0.5)
```

## Learn more

| I want to... | Read |
| --- | --- |
| Configure credentials, timeouts or TLS | [Setup](https://github.com/mathisarends/hueify/blob/main/docs/guides/setup.md) |
| Set colors, transitions and effects | [Lights](https://github.com/mathisarends/hueify/blob/main/docs/guides/lights.md) |
| Work with rooms, zones and scenes | [Rooms and scenes](https://github.com/mathisarends/hueify/blob/main/docs/guides/rooms-and-scenes.md) |
| Look things up, read state, use sensors and devices | [Resources](https://github.com/mathisarends/hueify/blob/main/docs/guides/resources.md) |
| Follow changes and survive connection loss | [Events](https://github.com/mathisarends/hueify/blob/main/docs/guides/events.md) |
| Build light shows | [Entertainment](https://github.com/mathisarends/hueify/blob/main/docs/guides/entertainment.md) |
| Check which bridge endpoints are covered | [CLIP v2 coverage](https://github.com/mathisarends/hueify/blob/main/docs/clip-v2-coverage.md) |
| Copy a script that runs | [Examples](https://github.com/mathisarends/hueify/tree/main/examples) |

Upgrading? Read the [changelog](https://github.com/mathisarends/hueify/blob/main/CHANGELOG.md)
and the [migration guide](https://github.com/mathisarends/hueify/blob/main/docs/migration.md).
Want to contribute? Start with
[development](https://github.com/mathisarends/hueify/blob/main/docs/development.md).

Released under the [MIT License](https://github.com/mathisarends/hueify/blob/main/LICENSE).
