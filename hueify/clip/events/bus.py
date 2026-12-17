from collections.abc import Collection
from uuid import UUID

from hueify.clip.events.subscription import Subscription
from hueify.clip.events.watcher import Watcher
from hueify.clip.models import HueEvent, ResourceType

DEFAULT_EVENT_QUEUE_SIZE = 256

type EventResourceType = ResourceType | str


class EventBus:
    def __init__(self, capacity: int = DEFAULT_EVENT_QUEUE_SIZE) -> None:
        if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 1:
            raise ValueError("The event queue size must be a positive integer")
        self._capacity = capacity
        self._watchers: tuple[Watcher, ...] = ()

    @property
    def pending(self) -> int:
        return sum(watcher.pending for watcher in self._watchers)

    def watch[T: HueEvent](
        self,
        resource_type: EventResourceType,
        model: type[T],
        *,
        resource_ids: Collection[UUID] | None = None,
    ) -> Watcher[T]:
        watcher = Watcher(
            model,
            resource_type=str(resource_type),
            resource_ids=resource_ids,
            capacity=self._capacity,
            on_end=self._remove,
        )
        self._watchers = (*self._watchers, watcher)
        return watcher

    def offer(self, event: HueEvent) -> None:
        for watcher in self._watchers:
            watcher.offer(event)

    def open_watchers(self) -> None:
        for watcher in self._watchers:
            watcher.open()

    def close_watchers(self, error: Exception | None = None) -> None:
        for watcher in self._watchers:
            watcher.end(error, discard=error is None)

    def _remove(self, ended: Subscription) -> None:
        self._watchers = tuple(
            watcher for watcher in self._watchers if watcher is not ended
        )
