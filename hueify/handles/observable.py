"""Typed event sources shared by collections and individual handles."""

from collections.abc import AsyncGenerator
from dataclasses import dataclass
from uuid import UUID

from hueify.clip.events import EventHandler, EventStream
from hueify.clip.models import HueEvent, ResourceType


@dataclass(slots=True)
class _Binding[E: HueEvent]:
    handler: EventHandler[E]
    receive: EventHandler[HueEvent]


class Observable[E: HueEvent]:
    def __init__(
        self,
        events: EventStream,
        kind: ResourceType,
        model: type[E],
        *,
        resource_id: UUID | None = None,
    ) -> None:
        self._events = events
        self._kind = kind
        self._event_model = model
        self._resource_id = resource_id
        self._subscriptions: list[_Binding[E]] = []

    def watch(self) -> AsyncGenerator[E]:
        """Iterate partial changes, including sparse deletion events."""
        return self._events.watch(self._kind, self._event_model, self._resource_id)

    def on_change(self, handler: EventHandler[E]) -> EventHandler[E]:
        """Subscribe in a running event loop. Remove with off_change on this source."""

        async def receive(event: HueEvent) -> None:
            if isinstance(event, self._event_model) and (
                self._resource_id is None or self._resource_id == event.id
            ):
                await handler(event)

        self._events.ensure_started()
        self._subscriptions.append(_Binding(handler, receive))
        self._events.on(self._kind, receive)
        return handler

    def off_change(self, handler: EventHandler[E]) -> None:
        for binding in self._subscriptions:
            if binding.handler == handler:
                self._events.off(self._kind, binding.receive)
                self._subscriptions.remove(binding)
                return
