"""Use absolute settings and relative steps on one light."""

import asyncio

from hueify import Color, Hue

STEP_SECONDS = 2


async def main() -> None:
    async with Hue() as hue:
        desk = await hue.lights.by_name("Desk")
        await desk.identify()
        await asyncio.sleep(STEP_SECONDS)
        await desk.on(brightness=60, color=Color.from_kelvin(2700))
        await asyncio.sleep(STEP_SECONDS)
        await desk.dim(10)
        await asyncio.sleep(STEP_SECONDS)
        await desk.brighten(20)
        await asyncio.sleep(STEP_SECONDS)
        await desk.set(brightness=30)
        await asyncio.sleep(STEP_SECONDS)
        await desk.off(fade=1)


if __name__ == "__main__":
    asyncio.run(main())
