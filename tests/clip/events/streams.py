import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from uuid import UUID

import httpx2

from hueify.clip import EventStream


@asynccontextmanager
async def managed_stream(stream: EventStream) -> AsyncIterator[None]:
    """Let the test choose when to start and always bound shutdown."""
    try:
        yield
    finally:
        async with asyncio.timeout(1):
            await stream.stop()


@dataclass(slots=True)
class EventSource:
    """The event stream of a bridge whose REST side stays silent."""

    chunks: asyncio.Queue[bytes] = field(default_factory=asyncio.Queue)
    requests: list[httpx2.Request] = field(default_factory=list)
    status: int = 200

    def send(self, number: int, kind: str = "light") -> None:
        change = {"id": str(UUID(int=number)), "type": kind}
        msg = json.dumps([{"type": "update", "data": [change]}])
        self.chunks.put_nowait(f"data: {msg}\n\n".encode())

    def respond(self, request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == "/eventstream/clip/v2"
        self.requests.append(request)
        return httpx2.Response(
            self.status,
            headers={"Content-Type": "text/event-stream"},
            content=self.body(),
        )

    def disconnect(self) -> None:
        self.chunks.put_nowait(b"")

    async def body(self) -> AsyncIterator[bytes]:
        while chunk := await self.chunks.get():
            yield chunk
