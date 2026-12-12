"""Apply reusable colors through a single command."""

import asyncio

from hueify import Color, Hue

PALETTE = (
    Color.kelvin(2700),
    Color.hex("#ff8800"),
    Color.rgb(0, 128, 255),
    Color.named("gold"),
    Color.xy(0.5, 0.4),
)

STEP_SECONDS = 2


async def main() -> None:
    async with Hue() as hue:
        desk = await hue.lights.by_name("Desk")
        capabilities = await desk.capabilities()
        for color in PALETTE:
            if color.coordinates is not None and not capabilities.supports_color:
                continue
            if color.mirek is not None and not capabilities.supports_temperature:
                continue
            await desk.on(color=color, fade=1)
            await asyncio.sleep(STEP_SECONDS)


if __name__ == "__main__":
    asyncio.run(main())
