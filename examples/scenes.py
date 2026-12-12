"""Activate a scene within its room, then cycle its palette."""

import asyncio

from hueify import Hue

STEP_SECONDS = 5


async def main() -> None:
    async with Hue() as hue:
        office = await hue.rooms.by_name("Office")
        for scene in await office.scenes.list():
            print(scene.name)
        relax = await office.scenes.by_name("Relax")
        await relax.activate(brightness=40, fade=2)
        await asyncio.sleep(STEP_SECONDS)
        await relax.activate(dynamic=True)


if __name__ == "__main__":
    asyncio.run(main())
