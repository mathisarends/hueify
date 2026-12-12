"""Every command a single light understands."""

import asyncio

from hueify import Hueify

# adjust to a light name that exists in your setup
LIGHT_NAME = "Desk"
STEP_SECONDS = 1
IDENTIFY_SECONDS = 2


async def main() -> None:
    async with Hueify() as hue:
        light = await hue.lights.find_by_name(LIGHT_NAME)
        lights = hue.lights

        await lights.turn_on(light.id)
        await asyncio.sleep(STEP_SECONDS)

        await lights.turn_off(light.id)
        await asyncio.sleep(STEP_SECONDS)

        # toggle reads the current state and flips it
        await lights.toggle(light.id)
        await asyncio.sleep(STEP_SECONDS)

        # absolute brightness in percent; 0 switches the light off
        await lights.set_brightness(light.id, 80)
        await asyncio.sleep(STEP_SECONDS)

        # relative steps, applied by the bridge without reading first
        await lights.dim(light.id, by=30)
        await asyncio.sleep(STEP_SECONDS)
        await lights.brighten(light.id)
        await asyncio.sleep(STEP_SECONDS)

        # warm white in kelvin, the bridge works in mirek
        await lights.set_color_temperature(light.id, 2200, brightness=60)
        await asyncio.sleep(STEP_SECONDS)

        await lights.set_hex(light.id, "#8800ff")
        await asyncio.sleep(STEP_SECONDS)

        # set_state sends exactly what you pass and nothing else
        await lights.set_state(light.id, on=True, brightness=45, kelvin=4000)
        await asyncio.sleep(STEP_SECONDS)

        # make the lamp breathe so you can tell which one it is
        await lights.identify(light.id)
        await asyncio.sleep(IDENTIFY_SECONDS)

        is_on = await lights.is_on(light.id)
        print("still on:", is_on)
        await lights.turn_off(light.id, transition=2)


if __name__ == "__main__":
    asyncio.run(main())
