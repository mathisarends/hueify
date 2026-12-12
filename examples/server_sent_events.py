"""Combine callbacks and an async iterator on one event stream."""

import asyncio

from hueify import ConnectionStatus, Hue
from hueify.clip.models import LightEvent


async def main() -> None:
    async with Hue() as hue:

        @hue.events.on_connection_change
        async def on_connection(status: ConnectionStatus) -> None:
            print("Connected", status.connected)

        @hue.lights.on_change
        async def on_light(event: LightEvent) -> None:
            print("Light", event.id, event.is_on, event.brightness)

        async for event in hue.scenes.watch():
            print("Scene", event.id, event.status)


if __name__ == "__main__":
    asyncio.run(main())
