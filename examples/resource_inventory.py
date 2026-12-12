"""Discover all bridge resources and resolve their owner references."""

import asyncio

from hueify import Hue


async def main() -> None:
    async with Hue() as hue:
        response = await hue.clip.resources.list()
        for resource in response.data:
            print(resource.type, resource.id, getattr(resource, "name", None))
        for error in response.errors:
            print("bridge error:", error.description)

        response = await hue.clip.lights.list()
        response.raise_for_errors()
        lights = response.data
        if lights:
            device = await hue.clip.resources.get_one(lights[0].owner)
            print("first light belongs to:", device.model_dump(mode="json"))


if __name__ == "__main__":
    asyncio.run(main())
