"""Receive changes for a single lamp until interrupted."""

import asyncio

from hueify import Hue


async def main() -> None:
    async with Hue() as hue:
        desk = await hue.lights.by_name("Desk")
        # Subscribe first, so that no change falls between reading and watching.
        async with desk.watch() as changes:
            state = await desk.read()
            print("Current state", state)
            async for change in changes:
                if change.operation == "delete":
                    break
                if change.brightness is not None:
                    print("Brightness", change.brightness)


if __name__ == "__main__":
    asyncio.run(main())
