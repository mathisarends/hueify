"""Change events, the same way on collections and on single handles."""

from typing import Literal
from uuid import UUID

from hueify.clip import EventStream, Watch
from hueify.clip.models import HueEvent, ResourceType


class Observable[E: HueEvent]:
    """Follow changes matching a model, optionally scoped to a type or ID."""

    def __init__(
        self,
        events: EventStream,
        kind: ResourceType | Literal["*"],
        model: type[E],
        *,
        resource_id: UUID | None = None,
    ) -> None:
        self._events = events
        self._event_kind = kind
        self._event_model = model
        self._event_source = resource_id

    def watch(self) -> Watch[E]:
        """Iterate over changes. An event contains only the fields that changed.

        Enter the watch with ``async with`` to subscribe before you trigger a change.
        """
        return self._events.watch(
            self._event_kind, self._event_model, resource_id=self._event_source
        )
