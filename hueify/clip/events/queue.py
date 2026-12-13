import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from hueify.clip.events.bus import EventBus
from hueify.clip.models import HueEvent

logger = logging.getLogger(__name__)

DEFAULT_EVENT_QUEUE_SIZE = 256


@dataclass(frozen=True, slots=True, eq=False)
class _Recovery:
    """Marks where the connection came back between the queued events."""

    announce: Callable[[], Awaitable[None]]


class EventQueue:
    """Pass events on to watchers, and to handlers in order and one at a time.

    Handlers have a fixed capacity. Reading from the bridge pauses beyond it, so
    only events that a handler is waiting for take up space.
    """

    def __init__(self, bus: EventBus, capacity: int = DEFAULT_EVENT_QUEUE_SIZE) -> None:
        if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 1:
            raise ValueError("The event queue size must be a positive integer")
        self._bus = bus
        self._queue: asyncio.Queue[HueEvent | _Recovery] = asyncio.Queue(capacity)
        self._newest: HueEvent | _Recovery | None = None
        self._recovery: _Recovery | None = None

    @property
    def pending(self) -> int:
        return self._queue.qsize()

    async def dispatch(self, event: HueEvent) -> HueEvent:
        self._bus.offer(event)
        if self._bus.has_handlers(event):
            await self._put(event)
        return event

    async def announce_recovery(self, announce: Callable[[], Awaitable[None]]) -> None:
        """Call ``announce`` after the events queued so far and before later ones.

        Only the latest recovery is announced. State that a handler re-reads for
        an older one would be overwritten by the events queued since.
        """
        if self._recovery is not None and self._newest is self._recovery:
            return
        self._recovery = _Recovery(announce)
        await self._put(self._recovery)
        # An idle worker starts right away, so even a brief connection is announced.
        await asyncio.sleep(0)

    async def run(self) -> None:
        while True:
            item = await self._queue.get()
            try:
                if not isinstance(item, _Recovery):
                    await self._bus.dispatch(item)
                elif item is self._recovery:
                    self._recovery = None
                    await item.announce()
            except Exception:
                # A failed dispatch must leave the worker available for later events.
                logger.exception("Error processing queued event")
            finally:
                self._queue.task_done()

    async def join(self) -> None:
        """Wait until queued events and their active handlers have finished."""
        await self._queue.join()

    def clear(self) -> None:
        self._recovery = None
        while not self._queue.empty():
            self._queue.get_nowait()
            self._queue.task_done()

    async def _put(self, item: HueEvent | _Recovery) -> None:
        self._newest = item
        if self._queue.full():
            logger.warning(
                "SSE event queue is full (%d); waiting for handlers",
                self._queue.maxsize,
            )
        await self._queue.put(item)
