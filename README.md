# Hueify

[![PyPI version](https://img.shields.io/pypi/v/hueify?style=for-the-badge&logo=pypi&logoColor=white&color=3776AB)](https://pypi.org/project/hueify/)
[![Python 3.13+](https://img.shields.io/badge/python-3.13%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![CI status](https://img.shields.io/github/actions/workflow/status/mathisarends/hueify/ci.yaml?branch=main&style=for-the-badge&logo=githubactions&logoColor=white&label=CI)](https://github.com/mathisarends/hueify/actions/workflows/ci.yaml)
[![License: MIT](https://img.shields.io/badge/license-MIT-22c55e?style=for-the-badge)](https://github.com/mathisarends/hueify/blob/main/LICENSE)

Control your Philips Hue lights from async Python.

Hueify talks to your Hue Bridge over the local network. Lights, rooms and zones
share the same commands, changes reach your code as they happen, and everything
the bridge returns is a typed model.

## Get started

**1. Install Hueify**

```bash
pip install hueify
```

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

Use the names you see in the Hue app:

```python
import asyncio

from hueify import Hueify


async def main() -> None:
    async with Hueify() as hue:
        desk = await hue.lights.find_by_name("Desk")

        await hue.lights.turn_on(desk.id, brightness=60)
        await hue.lights.set_hex(desk.id, "#ff8800")


asyncio.run(main())
```

## What you can do

The snippets below run inside the same `async with Hueify() as hue:` block.

### Control a whole room

Every light command also works on `hue.rooms` and `hue.zones`:

```python
office = await hue.rooms.find_by_name("Office")

await hue.rooms.turn_on(office.id, brightness=70)            # percent
await hue.rooms.set_color_temperature(office.id, 2700)       # kelvin
await hue.rooms.brighten(office.id, by=10)
await hue.rooms.turn_off(office.id, transition=3)            # fade out over 3 seconds
```

See [all commands](https://github.com/mathisarends/hueify/blob/main/docs/guides/lights.md).

### Play a scene

```python
relax = await hue.scenes.find_by_name("Relax", group_id=office.id)

await hue.scenes.activate(relax.id, transition=2)
```

### React to changes

Get notified when a light changes, whether through your code, the Hue app or a
wall switch:

```python
from hueify.models import LightEvent, ResourceType


@hue.on(ResourceType.LIGHT)
async def on_light(event: LightEvent) -> None:
    print(event.id, event.is_on, event.brightness)


await hue.start_stream()
await asyncio.Event().wait()  # keep listening
```

An event contains only what changed; everything else is `None`. Lost connections
[recover on their own](https://github.com/mathisarends/hueify/blob/main/docs/guides/events.md#reconnects).

### Read sensors

```python
for sensor in (await hue.temperatures.list()).data:
    print(sensor.celsius)
```

Motion, light level, buttons, batteries and
[every other resource](https://github.com/mathisarends/hueify/blob/main/docs/guides/resources.md)
work the same way.

### Stream a light show

Normal commands are too slow for music or games. An entertainment area from your
Hue app takes about 25 color updates per second:

```bash
pip install "hueify[entertainment]"
```

```python
area = await hue.entertainment.find_by_name("TV")

async with hue.entertainment.stream(area) as stream:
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
