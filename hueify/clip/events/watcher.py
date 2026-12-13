from collections.abc import Callable, Collection
from uuid import UUID

from hueify.clip.events.subscription import Subscription
from hueify.clip.models import HueEvent
from hueify.errors import EventOverflowError


class Watcher[T: HueEvent](Subscription[T]):
    """A subscription to matching bridge events, which must not get lost silently."""

    def __init__(
        self,
        model: type[T],
        *,
        resource_type: str,
        resource_ids: Collection[UUID] | None,
        capacity: int,
        on_end: Callable[[Subscription[T]], None],
    ) -> None:
        super().__init__(capacity, on_end=on_end)
        self._model = model
        self._resource_type = resource_type
        self._resource_ids = resource_ids

    def offer(self, item: HueEvent) -> None:
        """Buffer a matching event, or end the subscription if there is no room."""
        if not isinstance(item, self._model) or not self._covers(item):
            return
        if self.full:
            self.end(
                EventOverflowError(
                    "Watch buffer full. Read current state and resubscribe."
                )
            )
        else:
            super().offer(item)

    def _covers(self, event: HueEvent) -> bool:
        return self._resource_type in {"*", str(event.type)} and (
            self._resource_ids is None or event.id in self._resource_ids
        )
