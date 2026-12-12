"""Choose an exact name, narrow the room or reuse a known ID."""

import asyncio

from hueify import AmbiguousResourceError, Hue, ResourceNotFoundError


async def main() -> None:
    async with Hue() as hue:
        for light in await hue.lights.list():
            print(light.name, light.id)

        try:
            desk = await hue.lights.by_name("Desk")
        except AmbiguousResourceError as error:
            print("Matching IDs", error.candidates)
            desk = await hue.lights.by_name("Desk", room="Office")
        except ResourceNotFoundError as error:
            print(error)
            return

        same_desk = hue.lights.by_id(desk.id)
        state = await same_desk.read()
        print(state)


if __name__ == "__main__":
    asyncio.run(main())
