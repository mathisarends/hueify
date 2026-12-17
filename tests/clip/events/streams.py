import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from uuid import UUID

import httpx2

from hueify.clip import EventStream


@asynccontextmanager
async def managed_stream(stream: EventStream) -> AsyncIterator[None]:
    try:
        yield
    finally:
        async with asyncio.timeout(1):
            await stream.stop()


@dataclass(slots=True)
class EventSource:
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


type Answer = Callable[[httpx2.Request], Awaitable[httpx2.Response]]

EVENT_STREAM_HEADERS = {"Content-Type": "text/event-stream"}
SSE_GREETING = b": hi\n\n"


async def never_returns() -> None:
    await asyncio.Event().wait()


def refuse(error: Exception) -> Answer:
    async def answer(request: httpx2.Request) -> httpx2.Response:
        raise error

    return answer


async def never_answer(request: httpx2.Request) -> httpx2.Response:
    await never_returns()
    raise AssertionError("unreachable")


async def reject_key(request: httpx2.Request) -> httpx2.Response:
    return httpx2.Response(401)


def stay_open(
    *, answered: asyncio.Event | None = None, after: asyncio.Event | None = None
) -> Answer:
    async def body() -> AsyncIterator[bytes]:
        yield SSE_GREETING
        await never_returns()

    async def answer(request: httpx2.Request) -> httpx2.Response:
        if after is not None:
            await after.wait()
        if answered is not None:
            answered.set()
        return httpx2.Response(200, headers=EVENT_STREAM_HEADERS, content=body())

    return answer


def open_then_fail(error: Exception) -> Answer:
    async def body() -> AsyncIterator[bytes]:
        yield SSE_GREETING
        raise error

    async def answer(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, headers=EVENT_STREAM_HEADERS, content=body())

    return answer


@dataclass(slots=True)
class ScriptedBridge:
    answers: Sequence[Answer]
    connections: int = 0

    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self._respond)

    async def _respond(self, request: httpx2.Request) -> httpx2.Response:
        answer = self.answers[min(self.connections, len(self.answers) - 1)]
        self.connections += 1
        return await answer(request)
