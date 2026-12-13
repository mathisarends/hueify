# Hueify

[![PyPI version](https://img.shields.io/pypi/v/hueify?style=for-the-badge&logo=pypi&logoColor=white&color=3776AB)](https://pypi.org/project/hueify/)
[![Python 3.13+](https://img.shields.io/badge/python-3.13%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![CI status](https://img.shields.io/github/actions/workflow/status/mathisarends/hueify/ci.yaml?branch=main&style=for-the-badge&logo=githubactions&logoColor=white&label=CI)](https://github.com/mathisarends/hueify/actions/workflows/ci.yaml)
[![License: MIT](https://img.shields.io/badge/license-MIT-22c55e?style=for-the-badge)](https://github.com/mathisarends/hueify/blob/main/LICENSE)

Control Philips Hue lights, rooms and scenes from async Python. Use `Hue` to
find a resource once, read its state and react to changes.

## Get started

Install Hueify on Python 3.13 or later.

```bash
python -m pip install "hueify>=0.13.0"
```

Upgrading from 0.12.0? Keep your keys and follow the
[changelog](https://github.com/mathisarends/hueify/blob/main/CHANGELOG.md#0130---2026-12-13).
From 0.11.0 or older, start with the
[migration guide](https://github.com/mathisarends/hueify/blob/main/docs/migration.md).
For a new bridge, run setup once.

```bash
python -c "from hueify.onboarding import setup; setup()"
```

Press the bridge's link button when prompted. Copy the printed keys into a local
`.env` file and keep it out of version control.

Use the names from your Hue app.

```python
import asyncio

from hueify import Color, Hue


async def main() -> None:
    async with Hue() as hue:
        desk = await hue.lights.by_name("Desk", room="Office")
        await desk.on(brightness=60, color=Color.from_kelvin(2700), fade=2)
        state = await desk.read()
        print(state.name, state.is_on, state.brightness)


asyncio.run(main())
```

## Using the client

`by_name()` matches exactly after trimming spaces and ignoring case.
`by_id(light_id)` creates a handle without contacting the bridge.
Commands raise `HueifyError` on bridge failures. Brightness is a percentage
and `fade` is in seconds.

| Inside `async with Hue() as hue` | What it does |
| --- | --- |
| `await hue.lights.list()` | Get a handle for each light |
| `await hue.lights.read_all()` | Read all light states in one request |
| `await desk.set(brightness=30)` | Change brightness without switching power |
| `office = await hue.rooms.by_name("Office")` | Find a room |
| `await hue.groups.list()` | Get a handle for every room and zone |
| `await office.activate_scene("Focus")` | Recall a scene in that room |
| `await office.off(fade=5)` | Fade out the whole room |
| `await hue.home.off()` | Switch off every light of the bridge |

To react to motion, use the same client and the sensor's device name. Every handle and
collection has a `watch()`.

```python
hall = await hue.rooms.by_name("Hall")
motion = await hue.motion_sensors.by_name("Hall sensor")
async for event in motion.watch():
    if event.detected is True:
        await hall.on(brightness=30)
```

Use `hue.clip` for typed CLIP v2 endpoints and `hue.raw` for plain JSON.
For light shows, install `hueify[entertainment]` and use `area.stream()`.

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

[Changelog](https://github.com/mathisarends/hueify/blob/main/CHANGELOG.md) ·
[Development](https://github.com/mathisarends/hueify/blob/main/docs/development.md) ·
[MIT License](https://github.com/mathisarends/hueify/blob/main/LICENSE)
