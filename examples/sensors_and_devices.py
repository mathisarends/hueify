"""Read devices and sensors, then follow motion events."""

import asyncio

from hueify import Hue


async def main() -> None:
    async with Hue() as hue:
        for device in await hue.devices.list():
            print(device.name, device.id)
        batteries = await hue.clip.device_power.list()
        batteries.raise_for_errors()
        for battery in batteries.data:
            print(battery.owner, battery.power_state)
        for sensor in await hue.temperatures.read_all():
            print(sensor.celsius)
        for level in await hue.light_levels.read_all():
            print(level.lux)
        async for change in hue.motions.watch():
            if change.detected is not None:
                print(change.id, change.detected)


if __name__ == "__main__":
    asyncio.run(main())
