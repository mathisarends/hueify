"""Change events, the same way on collections and on single handles."""

from collections.abc import AsyncGenerator
from typing import Literal
from uuid import UUID

from hueify.clip import EventHandler, EventStream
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

    def watch(self) -> AsyncGenerator[E]:
        """Iterate over changes. An event contains only the fields that changed."""
        return self._events.watch(
            self._event_kind, self._event_model, resource_id=self._event_source
        )

    def on_change(self, handler: EventHandler[E]) -> EventHandler[E]:
        """Call the handler for every change. Needs a running event loop."""
        self._events.ensure_started()
        return self._events.on(
            self._event_kind,
            handler,
            model=self._event_model,
            resource_id=self._event_source,
        )

    def off_change(self, handler: EventHandler[E]) -> None:
        """Stop calling the handler, also if another handle of this ID added it."""
        self._events.off(
            self._event_kind,
            handler,
            model=self._event_model,
            resource_id=self._event_source,
        )
