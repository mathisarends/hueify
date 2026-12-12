"""Use native request models and inspect the raw JSON of the same light."""

import asyncio

from hueify import Hue, LightUpdate
from hueify.clip.models import DimmingState, OnState


async def main() -> None:
    async with Hue() as hue:
        desk = await hue.lights.by_name("Desk")
        response = await hue.clip.lights.update(
            desk.id,
            LightUpdate(on=OnState(on=True), dimming=DimmingState(brightness=50)),
        )
        response.raise_for_errors()
        print("Updated", response.data)

        payload = await hue.raw.get(f"light/{desk.id}")
        print(payload)


if __name__ == "__main__":
    asyncio.run(main())
