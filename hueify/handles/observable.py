"""Change events, the same way on collections and on single handles."""

from typing import Literal
from uuid import UUID
from warnings import deprecated

from hueify.clip import EventHandler, EventStream, Watch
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

    @deprecated("Iterate over watch() instead. Callbacks will be removed.")
    def on_change(self, handler: EventHandler[E]) -> EventHandler[E]:
        """Call the handler for every change. Needs a running event loop."""
        return self._events.add_handler(
            self._event_kind,
            handler,
            model=self._event_model,
            resource_id=self._event_source,
        )

    @deprecated("Leave or close a watch() instead. Callbacks will be removed.")
    def off_change(self, handler: EventHandler[E]) -> None:
        """Stop calling the handler, also if another handle of this ID added it."""
        self._events.remove_handler(
            self._event_kind,
            handler,
            model=self._event_model,
            resource_id=self._event_source,
        )
