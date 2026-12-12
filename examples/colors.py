"""Apply reusable colors through a single command."""

import asyncio

from hueify import Color, Hue

PALETTE = (
    Color.from_kelvin(2700),
    Color.from_hex("#ff8800"),
    Color.from_rgb(0, 128, 255),
    Color.from_name("gold"),
    Color.from_xy(0.5, 0.4),
)

STEP_SECONDS = 2


async def main() -> None:
    async with Hue() as hue:
        desk = await hue.lights.by_name("Desk")
        capabilities = await desk.capabilities()
        for color in PALETTE:
            is_white = color.kelvin is not None
            if is_white and not capabilities.supports_temperature:
                continue
            if not is_white and not capabilities.supports_color:
                continue
            await desk.on(color=color, fade=1)
            await asyncio.sleep(STEP_SECONDS)


if __name__ == "__main__":
    asyncio.run(main())
