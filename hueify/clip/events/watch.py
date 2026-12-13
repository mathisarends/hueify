import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Generator
from contextlib import contextmanager
from types import TracebackType
from typing import Self

from hueify.clip.events.subscription import Subscription


class Watch[T](AsyncIterator[T]):
    """One subscription for one consumer, read with ``async for``.

    Creating a watch does nothing yet. The first read subscribes. To subscribe
    before you trigger a change, enter the watch with ``async with``: the block
    starts once the subscription is ready and releases it on the way out.

    Without the block, a watch ends with ``aclose()``, with its source or when the
    task reading it is cancelled. Every call of ``watch()`` returns a new one.
    """

    def __init__(self, subscribe: Callable[[], Awaitable[Subscription[T]]]) -> None:
        self._subscription: Subscription[T] | None = None
        self._subscribe = subscribe
        self._in_use = False
        self._entered = False
        self._closed = False

    def __aiter__(self) -> Self:
        return self

    async def __anext__(self) -> T:
        with self._single_consumer():
            if self._closed:
                raise StopAsyncIteration
            try:
                subscription = await self._activate()
                return await subscription.get()
            except asyncio.CancelledError:
                # Leaving the block releases an entered watch, so a read that timed
                # out can be repeated. Nothing else would release a bare iterator.
                if not self._entered:
                    self._release()
                raise
            except BaseException:
                # Whatever ended the iteration, the source must let go of it.
                self._release()
                raise

    async def __aenter__(self) -> Self:
        with self._single_consumer():
            if self._closed:
                raise RuntimeError("This watch has ended. Call watch() for a new one")
            try:
                subscription = await self._activate()
                await subscription.wait_open()
            except BaseException:
                # A failed or cancelled entry has no exit that would clean up.
                self._release()
                raise
            self._entered = True
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.aclose()

    def __del__(self) -> None:
        # A bare ``break`` leaves the subscription to the garbage collector.
        self._release()

    async def aclose(self) -> None:
        """End the watch and discard unread items. Repeating it is harmless."""
        self._release()

    async def _activate(self) -> Subscription[T]:
        if self._subscription is None:
            self._subscription = await self._subscribe()
            if self._closed:
                # Another task closed the watch in the meantime.
                self._release()
        return self._subscription

    def _release(self) -> None:
        self._closed = True
        if self._subscription is not None:
            self._subscription.end(discard=True)

    @contextmanager
    def _single_consumer(self) -> Generator[None]:
        if self._in_use:
            raise RuntimeError(
                "Another task is using this watch. Call watch() once per consumer"
            )
        self._in_use = True
        try:
            yield
        finally:
            self._in_use = False
