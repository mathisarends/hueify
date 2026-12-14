"""Run with `uv run python benchmarks/clip_v2.py`; no bridge is contacted."""

import asyncio
import gc
import platform
import tracemalloc
from collections.abc import Awaitable, Callable
from statistics import median
from time import perf_counter
from uuid import UUID

import httpx2
from pydantic import TypeAdapter

from hueify import LightEvent, Lights
from hueify.clip import ClipClient
from hueify.clip.events.bus import (  # smelt: ignore[api/forbidden-module-import] -- Times one internal.
    EventBus,
)
from hueify.clip.models import HueApiResponse, Light, LightUpdate, OnState
from hueify.credentials import HueBridgeCredentials

RESOURCE_ID = UUID("00000000-0000-0000-0000-000000000001")
SAMPLES = 5


class MemoryTransport(httpx2.AsyncBaseTransport):
    def __init__(self, read: httpx2.Response, write: httpx2.Response) -> None:
        self.read = read
        self.write = write

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        response = self.read if request.method == "GET" else self.write
        return httpx2.Response(200, content=response.content)


async def measure(
    label: str, operation: Callable[[], Awaitable[object]], iterations: int
) -> None:
    for _ in range(10):
        await operation()
    samples = []
    for _ in range(SAMPLES):
        gc.collect()
        started = perf_counter()
        for _ in range(iterations):
            await operation()
        samples.append((perf_counter() - started) / iterations * 1_000_000)
    print(f"{label}: {median(samples):.2f} us/op")


def measure_peak_memory(label: str, operation: Callable[[], object]) -> None:
    peaks = []
    for _ in range(SAMPLES):
        gc.collect()
        tracemalloc.start()
        result = operation()
        peaks.append(tracemalloc.get_traced_memory()[1] / 1024)
        tracemalloc.stop()
        del result
    print(f"{label}: {median(peaks):.1f} KiB peak Python allocations")


async def main() -> None:
    print(f"Python {platform.python_version()}, {platform.system()}, {SAMPLES} samples")
    read = httpx2.Response(
        200,
        json={
            "data": [
                {
                    "id": str(RESOURCE_ID),
                    "type": "light",
                    "owner": {"rid": str(RESOURCE_ID), "rtype": "device"},
                    "metadata": {"name": f"Light {index}"},
                    "on": {"on": True},
                    "dimming": {"brightness": 50},
                    "color": {"xy": {"x": 0.3, "y": 0.4}},
                    "future_field": {"preserved": True},
                }
                for index in range(200)
            ],
            "errors": [],
        },
    )
    write = httpx2.Response(
        200, json={"data": [{"rid": str(RESOURCE_ID), "rtype": "light"}], "errors": []}
    )
    credentials = HueBridgeCredentials(HUE_BRIDGE_IP="192.0.2.1", HUE_APP_KEY="a" * 40)
    transport = MemoryTransport(read, write)
    async with ClipClient(credentials, transport=transport) as clip:
        lights = Lights(clip)
        update = LightUpdate(on=OnState(on=True))
        bus = EventBus()
        event = LightEvent(id=RESOURCE_ID)

        async def construct() -> ClipClient:
            return ClipClient(credentials, transport=transport)

        async def offer() -> None:
            bus.offer(event)

        await measure("GET 200 lights (in-memory HTTP)", clip.lights.list, 300)
        await measure(
            "PUT response (in-memory HTTP)",
            lambda: clip.lights.update(RESOURCE_ID, update),
            2000,
        )
        await measure(
            "Exact name lookup (in-memory HTTP)",
            lambda: lights.by_name("Light 100"),
            300,
        )
        await measure("Event without subscribers", offer, 20000)
        await measure("Client construction", construct, 2000)

        adapter = TypeAdapter(HueApiResponse[Light])
        measure_peak_memory(
            "200 lights via json() + validate_python()",
            lambda: adapter.validate_python(read.json()),
        )
        measure_peak_memory(
            "200 lights via validate_json()",
            lambda: adapter.validate_json(read.content),
        )


if __name__ == "__main__":
    asyncio.run(main())
