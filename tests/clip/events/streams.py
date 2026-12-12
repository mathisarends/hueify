import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from hueify.clip import EventStream


@asynccontextmanager
async def managed_stream(stream: EventStream) -> AsyncIterator[None]:
    """Let the test choose when to start and always bound shutdown."""
    try:
        yield
    finally:
        async with asyncio.timeout(1):
            await stream.stop()
