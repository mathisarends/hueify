"""Discover a light, change it and read the bridge state."""

import asyncio

from hueify import Color, Hue

STEP_SECONDS = 2


async def main() -> None:
    async with Hue() as hue:
        for state in await hue.lights.read_all():
            print(state.name, state.is_on, state.brightness)

        desk = await hue.lights.by_name("Desk")
        await desk.on(brightness=60, color=Color.from_kelvin(2700), fade=1)
        await asyncio.sleep(STEP_SECONDS)
        current = await desk.read()
        print(desk.name, current.brightness)
        await desk.off(fade=2)


if __name__ == "__main__":
    asyncio.run(main())
