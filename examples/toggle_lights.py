"""A light switch: flip whatever state the light is in right now."""

import asyncio

from hueify import Hueify

# adjust to a light name that exists in your setup
LIGHT_NAME = "Desk"
STEP_SECONDS = 2
FADE_WAIT_SECONDS = 3


async def main() -> None:
    async with Hueify() as hue:
        light = await hue.lights.find_by_name(LIGHT_NAME)

        is_on = await hue.lights.is_on(light.id)
        print("on:", is_on)

        await hue.lights.toggle(light.id)
        await asyncio.sleep(STEP_SECONDS)
        is_on = await hue.lights.is_on(light.id)
        print("on:", is_on)

        await hue.lights.toggle(light.id, transition=2)
        await asyncio.sleep(FADE_WAIT_SECONDS)
        is_on = await hue.lights.is_on(light.id)
        print("on:", is_on)


if __name__ == "__main__":
    asyncio.run(main())
