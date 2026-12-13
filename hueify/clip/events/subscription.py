from __future__ import annotations

import asyncio
from collections.abc import Callable


class Subscription[T]:
    """What one watch has yet to read, buffered apart from every other watch.

    A subscription leaves its source as soon as it ends, whoever ends it. Its
    watch can still read what is left in the buffer.
    """

    def __init__(
        self, capacity: int, *, on_end: Callable[[Subscription[T]], None]
    ) -> None:
        self._items: asyncio.Queue[T] = asyncio.Queue(capacity)
        self._on_end = on_end
        self._open_or_ended = asyncio.Event()
        self._opened = False
        self._ended = False
        self._error: Exception | None = None

    @property
    def full(self) -> bool:
        return self._items.full()

    @property
    def pending(self) -> int:
        return self._items.qsize()

    def open(self) -> None:
        """Report that the source delivers from now on."""
        self._opened = True
        self._open_or_ended.set()

    async def wait_open(self) -> None:
        """Return once the source delivers. Raise if the subscription ends first."""
        await self._open_or_ended.wait()
        if self._opened:
            return
        if self._error is not None:
            raise self._error
        raise ConnectionError("The watch ended before the event stream was connected")

    def offer(self, item: T) -> None:
        """Buffer an item, at the cost of the oldest one if there is no room."""
        if self._ended:
            return
        if self.full:
            self._items.get_nowait()
        self._items.put_nowait(item)

    async def get(self) -> T:
        try:
            return await self._items.get()
        except asyncio.QueueShutDown:
            pass
        # Raised outside the except block, so the error keeps the cause it came with.
        if self._error is not None:
            raise self._error
        raise StopAsyncIteration

    def end(self, error: Exception | None = None, *, discard: bool = False) -> None:
        """Accept nothing more. Only the first end decides about the error."""
        if not self._ended:
            self._ended = True
            self._error = error
            self._on_end(self)
        self._items.shutdown(immediate=discard)
        self._open_or_ended.set()
