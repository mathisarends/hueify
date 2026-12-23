import asyncio
import colorsys
import contextlib
import math

from hueify import EntertainmentStream, Frame, Hue, Tick
from hueify.entertainment import FrameSource

HUE_APP_ENTERTAINMENT_AREA = "Musikbereich"
COLOR_HOLD_SECONDS = 1
DIM_STEP_SECONDS = 0.04
WAVE_SECONDS = 10


class Wave(FrameSource):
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
        area = await hue.entertainment.by_name(HUE_APP_ENTERTAINMENT_AREA)
        state = await area.read()
        if state.is_streaming:
            print(
                f"{HUE_APP_ENTERTAINMENT_AREA} is already being streamed to "
                "by another application."
            )
            return

        async with area.stream() as stream:
            print(
                f"Streaming to {HUE_APP_ENTERTAINMENT_AREA}, "
                f"{len(stream.channels)} channels."
            )

            await push_colors_between_frames(stream)
            await dim_on_a_curve(stream)
            await let_a_source_paint_every_frame(stream)

        print(f"Sent {stream.stats.frames_sent} frames at {stream.rate} fps.")


async def push_colors_between_frames(stream: EntertainmentStream) -> None:
    for color in ("#ff0000", "#00ff00", "#0000ff"):
        stream.set_all(color)
        await asyncio.sleep(COLOR_HOLD_SECONDS)


async def dim_on_a_curve(stream: EntertainmentStream) -> None:
    for step in range(50):
        stream.set_all("#ffaa00", brightness_fraction=abs(math.cos(step / 8)))
        await asyncio.sleep(DIM_STEP_SECONDS)


async def let_a_source_paint_every_frame(stream: EntertainmentStream) -> None:
    positions = {channel.channel_id: channel.position.x for channel in stream.channels}
    with contextlib.suppress(TimeoutError):
        async with asyncio.timeout(WAVE_SECONDS):
            await stream.run(Wave(positions))


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main())
