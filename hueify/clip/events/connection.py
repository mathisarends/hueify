import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from hueify.clip.events.callbacks import CallbackContext
from hueify.clip.events.notices import Notices
from hueify.clip.events.watch import Watch

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ConnectionStatus:
    """Whether the bridge stream is open, since when, and when it last spoke."""

    connected: bool
    since: datetime
    last_event_at: datetime | None


type _Announcement = Callable[[], Awaitable[None]]
type ConnectionHandler = Callable[[ConnectionStatus], Awaitable[None]]


class StreamConnection:
    """Live state of the SSE connection, shared by the stream and its supervisor."""

    def __init__(
        self, *, on_open: Callable[[_Announcement], Awaitable[None]] | None = None
    ) -> None:
        """``on_open`` receives the call that tells the handlers, to make it later."""
        self._connected = False
        self._announced = False
        self._announcing = asyncio.Lock()
        self._since = _now()
        self._last_event_at: datetime | None = None
        self._handlers: list[ConnectionHandler] = []
        self._open_or_finished = asyncio.Event()
        self._on_open = on_open
        self._callbacks = CallbackContext()
        self._notices: Notices[ConnectionStatus] = Notices()

    @property
    def in_handler(self) -> bool:
        return self._callbacks.active

    @property
    def connected(self) -> bool:
        return self._connected

    @property
    def since(self) -> datetime:
        return self._since

    @property
    def last_event_at(self) -> datetime | None:
        return self._last_event_at

    @property
    def status(self) -> ConnectionStatus:
        return ConnectionStatus(
            connected=self._connected,
            since=self._since,
            last_event_at=self._last_event_at,
        )

    def watch(self) -> Watch[ConnectionStatus]:
        return self._notices.watch(current=lambda: self.status)

    def close_watches(self) -> None:
        self._notices.close()

    def on_change(self, handler: ConnectionHandler) -> ConnectionHandler:
        self._handlers.append(handler)
        return handler

    def off_change(self, handler: ConnectionHandler) -> None:
        if handler in self._handlers:
            self._handlers.remove(handler)

    def record_event(self) -> None:
        self._last_event_at = _now()

    async def wait_connected(self, timeout_seconds: float | None = None) -> bool:
        if self._connected or self.in_handler:
            # A disconnect callback must return before we can reconnect.
            return self._connected
        try:
            await asyncio.wait_for(self._open_or_finished.wait(), timeout_seconds)
        except TimeoutError:
            return False
        return self._connected

    def begin(self) -> None:
        self._open_or_finished.clear()

    def finish(self) -> None:
        """Release waiters when this run opens no further connection."""
        self._set(connected=False)
        self._open_or_finished.set()

    async def opened(self) -> None:
        self._set(connected=True)
        self._open_or_finished.set()
        if self._on_open is None:
            await self._announce()
        else:
            await self._on_open(self._announce)

    async def closed(self) -> None:
        self._set(connected=False)
        await self._announce()

    def _set(self, *, connected: bool) -> None:
        if self._connected != connected:
            self._connected = connected
            self._since = _now()
            self._open_or_finished.clear()
            self._notices.publish(self.status)

    async def _announce(self) -> None:
        """Tell the handlers, unless they already know the current state."""
        async with self._announcing:
            if self._announced == self._connected:
                return
            self._announced = self._connected
            status = self.status
            with self._callbacks.enter():
                results = await asyncio.gather(
                    *(handler(status) for handler in self._handlers),
                    return_exceptions=True,
                )
        for result in results:
            if isinstance(result, Exception):
                logger.error("Connection handler failed: %s", result)


def _now() -> datetime:
    return datetime.now(UTC)
