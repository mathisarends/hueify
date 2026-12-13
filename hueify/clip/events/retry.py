import asyncio
import logging
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Literal
from uuid import UUID

logger = logging.getLogger(__name__)

_MAX_PENDING = 16

type HandshakePhase = Literal["cookie", "server_hello", "server_finished"]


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


type RetryHandler = Callable[[RetryEvent], Awaitable[None]]


@dataclass(slots=True, eq=False)
class _Observer:
    """One handler and the retries it has yet to see. A full backlog drops the oldest."""

    handler: RetryHandler
    pending: deque[RetryEvent] = field(
        default_factory=lambda: deque(maxlen=_MAX_PENDING)
    )
    notifying: bool = False


class RetrySubscriptions:
    """Notify observers without delaying SSE backoff or DTLS retransmissions.

    Each observer has at most one running task, so it sees its retries in order
    and a stalled one holds on to a bounded number of them.
    """

    def __init__(self) -> None:
        self._observers: list[_Observer] = []
        self._tasks: set[asyncio.Task[None]] = set()

    def subscribe(self, handler: RetryHandler) -> RetryHandler:
        self._observers.append(_Observer(handler))
        return handler

    def unsubscribe(self, handler: RetryHandler) -> None:
        """Drop the handler and its backlog. A running call may still finish."""
        for observer in self._observers:
            if observer.handler == handler:
                self._observers.remove(observer)
                observer.pending.clear()
                return

    def emit(self, event: RetryEvent) -> None:
        for observer in self._observers:
            observer.pending.append(event)
            if not observer.notifying:
                observer.notifying = True
                task = asyncio.create_task(self._notify(observer))
                self._tasks.add(task)
                task.add_done_callback(self._tasks.discard)

    async def close(self) -> None:
        for observer in self._observers:
            observer.pending.clear()
        self._observers.clear()
        pending = self._tasks.difference((asyncio.current_task(),))
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.wait(pending)

    async def _notify(self, observer: _Observer) -> None:
        try:
            while observer.pending:
                event = observer.pending.popleft()
                try:
                    await observer.handler(event)
                except Exception:
                    # A failed call must not keep the observer from later retries.
                    logger.exception("Retry handler failed for %s", event)
        finally:
            observer.notifying = False
