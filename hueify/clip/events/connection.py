import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from hueify.clip.events.notices import Notices
from hueify.clip.events.retry import RetryEvent
from hueify.clip.events.watch import Watch


@dataclass(frozen=True, slots=True)
class ConnectionStatus:
    connected: bool
    since: datetime
    last_event_at: datetime | None


class StreamConnection:
    def __init__(self, *, on_open: Callable[[], None] | None = None) -> None:
        self._connected = False
        self._since = _now()
        self._last_event_at: datetime | None = None
        self._open_or_finished = asyncio.Event()
        self._on_open = on_open
        self._statuses: Notices[ConnectionStatus] = Notices()
        self._retries: Notices[RetryEvent] = Notices()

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
        return self._statuses.watch(current=lambda: self.status)

    def watch_retries(self) -> Watch[RetryEvent]:
        return self._retries.watch()

    def report_retry(self, event: RetryEvent) -> None:
        self._retries.publish(event)

    def close_watches(self) -> None:
        self._statuses.close()
        self._retries.close()

    def record_event(self) -> None:
        self._last_event_at = _now()

    async def wait_connected(self, timeout_seconds: float | None = None) -> bool:
        if self._connected:
            return True
        try:
            await asyncio.wait_for(self._open_or_finished.wait(), timeout_seconds)
        except TimeoutError:
            return False
        return self._connected

    def begin(self) -> None:
        self._open_or_finished.clear()

    def finish(self) -> None:
        self.closed()
        self._open_or_finished.set()

    def opened(self) -> None:
        self._set(connected=True)
        self._open_or_finished.set()
        if self._on_open is not None:
            self._on_open()

    def closed(self) -> None:
        self._set(connected=False)

    def _set(self, *, connected: bool) -> None:
        if self._connected != connected:
            self._connected = connected
            self._since = _now()
            self._open_or_finished.clear()
            self._statuses.publish(self.status)


def _now() -> datetime:
    return datetime.now(UTC)
