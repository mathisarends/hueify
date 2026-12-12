"""Use the same commands on lights, rooms and zones."""

import asyncio

from hueify import Color, Hue, LightControl


async def cozy(target: LightControl) -> None:
    await target.on(brightness=35, color=Color.from_kelvin(2200), fade=3)


async def main() -> None:
    async with Hue() as hue:
        office = await hue.rooms.by_name("Office")
        for light in await office.lights.read_all():
            print(light.name, light.is_on)
        for scene in await office.scenes.list():
            print(scene.name)
        await cozy(office)

        zone = await hue.zones.by_name("Desk area")
        await cozy(zone)


if __name__ == "__main__":
    asyncio.run(main())
