import asyncio
from collections.abc import Collection
from typing import Self
from uuid import UUID

from hueify.clip.models import HueEvent
from hueify.errors import EventOverflowError


class Watcher[T: HueEvent]:
    """Iterate over matching events, buffered apart from every other subscriber."""

    def __init__(
        self,
        model: type[T],
        *,
        resource_type: str,
        resource_ids: Collection[UUID] | None,
        capacity: int,
    ) -> None:
        self._model = model
        self._resource_type = resource_type
        self._resource_ids = resource_ids
        self._events: asyncio.Queue[T] = asyncio.Queue(capacity)
        self._error: Exception | None = None

    def __aiter__(self) -> Self:
        return self

    async def __anext__(self) -> T:
        try:
            return await self._events.get()
        except asyncio.QueueShutDown:
            if self._error is not None:
                raise self._error from None
            raise StopAsyncIteration from None

    def offer(self, event: HueEvent) -> None:
        """Buffer a matching event, or end the iteration if there is no room."""
        if not isinstance(event, self._model) or not self._covers(event):
            return
        try:
            self._events.put_nowait(event)
        except asyncio.QueueFull:
            self.close(
                EventOverflowError(
                    "Watch buffer full. Read current state and resubscribe."
                )
            )
        except asyncio.QueueShutDown:
            return

    def close(self, error: Exception | None = None) -> None:
        """Raise the error after the buffered events, or discard them without one."""
        if self._error is None:
            self._error = error
        self._events.shutdown(immediate=error is None)

    def _covers(self, event: HueEvent) -> bool:
        return self._resource_type in {"*", str(event.type)} and (
            self._resource_ids is None or event.id in self._resource_ids
        )
