"""Receive changes for a single lamp until interrupted."""

import asyncio

from hueify import Hue


async def main() -> None:
    async with Hue() as hue:
        desk = await hue.lights.by_name("Desk")
        state = await desk.read()
        print("Current state", state)
        async for event in desk.watch():
            if event.operation == "delete":
                break
            if event.brightness is not None:
                print("Brightness", event.brightness)


if __name__ == "__main__":
    asyncio.run(main())
