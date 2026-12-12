"""Use seconds or timedelta for transitions performed by the bridge."""

import asyncio
from datetime import timedelta

from hueify import Hue

STEP_SECONDS = 6


async def main() -> None:
    async with Hue() as hue:
        desk = await hue.lights.by_name("Desk")
        await desk.on(brightness=100, fade=timedelta(seconds=5))
        await asyncio.sleep(STEP_SECONDS)
        await desk.off(fade=2)


if __name__ == "__main__":
    asyncio.run(main())
