import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Generator
from contextlib import contextmanager
from types import TracebackType
from typing import Self

from hueify.clip.events.subscription import Subscription


class Watch[T](AsyncIterator[T]):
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
                if not self._entered:
                    self._release()
                raise
            except BaseException:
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
        self._release()

    async def aclose(self) -> None:
        self._release()

    async def _activate(self) -> Subscription[T]:
        if self._subscription is None:
            self._subscription = await self._subscribe()
            if self._closed:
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
