"""Controlling whole rooms and zones instead of single lights.

A room groups devices, a zone groups light services, and both are switched
through their grouped light. hueify resolves that service for you, so rooms
and zones understand the same commands as a single light - in one bridge
call instead of one call per lamp.
"""

import asyncio

from hueify import Hueify

# adjust to names that exist in your setup
ROOM_NAME = "Office"
ZONE_NAME = "Desk area"
STEP_SECONDS = 2
COLOR_FADE_WAIT_SECONDS = 3


async def main() -> None:
    async with Hueify() as hue:
        room_names = [room.name for room in (await hue.rooms.list()).data]
        print("Rooms:", room_names)
        zone_names = [zone.name for zone in (await hue.zones.list()).data]
        print("Zones:", zone_names)

        office = await hue.rooms.find_by_name(ROOM_NAME)

        for light in await hue.rooms.lights(office.id):
            print(f"  light: {light.name} (on={light.is_on})")

        for scene in await hue.rooms.scenes(office.id):
            print(f"  scene: {scene.name}")

        await hue.rooms.turn_on(office.id, brightness=70, transition=1)
        is_on = await hue.rooms.is_on(office.id)
        print(f"{ROOM_NAME} is on:", is_on)
        await asyncio.sleep(STEP_SECONDS)

        await hue.rooms.set_color_temperature(office.id, 2200, transition=2)
        await asyncio.sleep(COLOR_FADE_WAIT_SECONDS)

        await hue.rooms.dim(office.id, by=40)
        await asyncio.sleep(STEP_SECONDS)

        # zones expose exactly the same commands
        zone = await hue.zones.find_by_name(ZONE_NAME)
        await hue.zones.set_rgb(zone.id, red=255, green=180, blue=107, brightness=55)
        await asyncio.sleep(STEP_SECONDS)

        await hue.rooms.turn_off(office.id, transition=3)
        await hue.zones.turn_off(zone.id, transition=3)


if __name__ == "__main__":
    asyncio.run(main())
