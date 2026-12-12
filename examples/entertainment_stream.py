"""Stream colors to an entertainment area over UDP.

Needs the optional extra and a client key:

    pip install "hueify[entertainment]"

Call `hueify.onboarding.setup()` in Python and set `HUE_CLIENT_KEY` from its output.
"""

import asyncio
import colorsys
import contextlib
import math

from hueify import Frame, Hue, Tick

AREA_NAME = "Musikbereich"  # an entertainment area from your Hue app
COLOR_HOLD_SECONDS = 1
DIM_STEP_SECONDS = 0.04
WAVE_SECONDS = 10


class Wave:
    """A hue that travels through the room from left to right.

    A source paints one frame at a time and nothing else - where the colors
    come from is its own business, be it an audio analysis, a screen grabber or
    trigonometry.
    """

    def __init__(self, positions: dict[int, float], speed: float = 0.3) -> None:
        self._positions = positions
        self._speed = speed

    def render(self, frame: Frame, tick: Tick) -> None:
        for channel_id, x in self._positions.items():
            hue = (tick.elapsed * self._speed + (x + 1) / 4) % 1
            red, green, blue = colorsys.hsv_to_rgb(hue, 1.0, 1.0)
            frame.set(
                channel_id, (round(red * 255), round(green * 255), round(blue * 255))
            )


async def main() -> None:
    async with Hue() as hue:
        area = await hue.entertainment.by_name(AREA_NAME)
        state = await area.read()
        if state.is_streaming:
            print(f"{AREA_NAME} is already being streamed to by another application.")
            return

        async with area.stream() as stream:
            print(f"Streaming to {AREA_NAME}, {len(stream.channels)} channels.")

            # Push: set colors whenever you have them, the stream keeps sending
            # at its own rate in between.
            for color in ("#ff0000", "#00ff00", "#0000ff"):
                stream.set_all(color)
                await asyncio.sleep(COLOR_HOLD_SECONDS)

            # Or dim the whole area on a curve, one write per step.
            for step in range(50):
                stream.set_all("#ffaa00", brightness_fraction=abs(math.cos(step / 8)))
                await asyncio.sleep(DIM_STEP_SECONDS)

            # Pull: hand over every frame to a source until it is done.
            positions = {
                channel.channel_id: channel.position.x for channel in stream.channels
            }
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(WAVE_SECONDS):
                    await stream.run(Wave(positions))

        print(f"Sent {stream.stats.frames_sent} frames at {stream.rate} fps.")


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main())
