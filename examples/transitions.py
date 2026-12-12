"""Fading changes over time instead of jumping to them.

Every command takes a transition: seconds as a number, or a timedelta.
The bridge runs the fade, so nothing has to be stepped from Python.
"""

import asyncio
from datetime import timedelta

from hueify import Hueify

# adjust to a light name that exists in your setup
LIGHT_NAME = "Desk"
HOLD_SECONDS = 1
SUNRISE_SECONDS = 10
BLUE_FADE_SECONDS = 3


async def main() -> None:
    async with Hueify() as hue:
        light = await hue.lights.find_by_name(LIGHT_NAME)

        # a slow sunrise: start deep warm and barely visible
        await hue.lights.turn_on(light.id, brightness=1, kelvin=2000)
        await asyncio.sleep(HOLD_SECONDS)

        # then fade to bright daylight over ten seconds
        await hue.lights.set_state(
            light.id,
            brightness=100,
            kelvin=4000,
            transition=timedelta(seconds=SUNRISE_SECONDS),
        )
        await asyncio.sleep(SUNRISE_SECONDS + HOLD_SECONDS)

        # seconds as a plain number work just as well
        await hue.lights.set_hex(light.id, "#3355ff", transition=BLUE_FADE_SECONDS)
        await asyncio.sleep(BLUE_FADE_SECONDS + HOLD_SECONDS)

        # a fade of 0 is the default: change immediately
        await hue.lights.set_brightness(light.id, 30)
        await asyncio.sleep(HOLD_SECONDS)

        await hue.lights.turn_off(light.id, transition=timedelta(seconds=5))


if __name__ == "__main__":
    asyncio.run(main())
