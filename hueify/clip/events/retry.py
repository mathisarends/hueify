import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import Enum
from typing import Literal
from uuid import UUID

logger = logging.getLogger(__name__)

type HandshakePhase = Literal["cookie", "server_hello", "server_finished"]


class StreamEvent(Enum):
    """Local stream notifications accepted by Hueify.on and Hueify.off."""

    RETRY = "retry"


@dataclass(frozen=True, slots=True, kw_only=True)
class RetryEvent:
    """An upcoming retry. Attempts start at one and delay is in seconds."""

    source: Literal["sse", "entertainment"]
    attempt: int
    max_retries: int | None
    delay_seconds: float
    phase: HandshakePhase | None = None
    area_id: UUID | None = None

    def __str__(self) -> str:
        source = "SSE" if self.source == "sse" else "Entertainment"
        limit = "" if self.max_retries is None else f"/{self.max_retries}"
        when = "now" if self.delay_seconds == 0 else f"in {self.delay_seconds:.1f}s"
        phase = f" ({self.phase})" if self.phase is not None else ""
        return f"{source}: retrying {self.attempt}{limit} {when}{phase}"


type RetryEmitter = Callable[[RetryEvent], None]
type RetryHandler = Callable[[RetryEvent], Awaitable[None]]


class RetrySubscriptions:
    """Schedule observers independently of SSE backoff and DTLS retransmissions."""

    def __init__(self) -> None:
        self._handlers: list[RetryHandler] = []
        self._tasks: set[asyncio.Task[None]] = set()

    def subscribe(self, handler: RetryHandler) -> RetryHandler:
        self._handlers.append(handler)
        return handler

    def unsubscribe(self, handler: RetryHandler) -> None:
        if handler in self._handlers:
            self._handlers.remove(handler)

    def emit(self, event: RetryEvent) -> None:
        for handler in tuple(self._handlers):
            task = asyncio.create_task(self._notify(handler, event))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

    async def close(self) -> None:
        self._handlers.clear()
        pending = self._tasks.difference((asyncio.current_task(),))
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.wait(pending)

    async def _notify(self, handler: RetryHandler, event: RetryEvent) -> None:
        try:
            await handler(event)
        except Exception:
            # Observer failures must not interrupt the next connection attempt.
            logger.exception("Retry handler failed for %s", event)
