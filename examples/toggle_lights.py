"""Read current power before flipping it."""

import asyncio

from hueify import Hue


async def main() -> None:
    async with Hue() as hue:
        desk = await hue.lights.by_name("Desk")
        await desk.toggle()


if __name__ == "__main__":
    asyncio.run(main())
