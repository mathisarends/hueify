import asyncio

from hueify import Hue

BEAT_SECONDS = 1.0


async def main() -> None:
    async with Hue() as hue, asyncio.TaskGroup() as tasks:
        tasks.create_task(report_connection(hue))
        tasks.create_task(report_retries(hue))
        tasks.create_task(report_scenes(hue))
        tasks.create_task(toggle_show(hue, tasks))


async def report_connection(hue: Hue) -> None:
    async for status in hue.events.watch_connection():
        print("Connected", status.connected)


async def report_retries(hue: Hue) -> None:
    async for retry in hue.events.watch_retries():
        print(retry)


async def report_scenes(hue: Hue) -> None:
    async for change in hue.scenes.watch():
        print("Scene", change.id, change.status)


async def toggle_show(hue: Hue, tasks: asyncio.TaskGroup) -> None:
    show: asyncio.Task[None] | None = None
    async for change in hue.buttons.watch():
        if change.button is None or change.button.last_event != "short_release":
            continue
        if show is None or show.done():
            show = tasks.create_task(pulse(hue))
        else:
            show.cancel()


async def pulse(hue: Hue) -> None:
    desk = await hue.lights.by_name("Desk")
    while True:
        await desk.on(brightness=80, fade=BEAT_SECONDS)
        await asyncio.sleep(BEAT_SECONDS)
        await desk.on(brightness=20, fade=BEAT_SECONDS)
        await asyncio.sleep(BEAT_SECONDS)


if __name__ == "__main__":
    asyncio.run(main())
