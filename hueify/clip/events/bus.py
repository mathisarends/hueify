import asyncio
import logging
from collections.abc import Awaitable, Callable, Collection
from dataclasses import dataclass
from typing import cast, overload
from uuid import UUID

from hueify.clip.events.callbacks import CallbackContext
from hueify.clip.events.subscription import Subscription
from hueify.clip.events.watcher import Watcher
from hueify.clip.models import HueEvent, ResourceType

logger = logging.getLogger(__name__)

type EventResourceType = ResourceType | str
type EventHandler[T: HueEvent] = Callable[[T], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class _Subscription:
    handler: EventHandler[HueEvent]
    model: type[HueEvent]
    resource_id: UUID | None

    def accepts(self, event: HueEvent) -> bool:
        return isinstance(event, self.model) and (
            self.resource_id is None or self.resource_id == event.id
        )


class EventBus:
    """Delivers each event to the subscribers of its type, and to those of ``"*"``.

    Watchers take an event at once. Handlers are awaited, so a queue feeds them.
    """

    def __init__(self) -> None:
        self._subscriptions: dict[str, list[_Subscription]] = {}
        self._watchers: tuple[Watcher, ...] = ()
        self._callbacks = CallbackContext()

    @property
    def in_handler(self) -> bool:
        return self._callbacks.active

    @overload
    def on[T: HueEvent](
        self,
        resource_type: EventResourceType,
        handler: EventHandler[T],
        *,
        model: type[HueEvent] = HueEvent,
        resource_id: UUID | None = None,
    ) -> EventHandler[T]: ...

    @overload
    def on[T: HueEvent](
        self,
        resource_type: EventResourceType,
        handler: None = None,
        *,
        model: type[HueEvent] = HueEvent,
        resource_id: UUID | None = None,
    ) -> Callable[[EventHandler[T]], EventHandler[T]]: ...

    def on[T: HueEvent](
        self,
        resource_type: EventResourceType,
        handler: EventHandler[T] | None = None,
        *,
        model: type[HueEvent] = HueEvent,
        resource_id: UUID | None = None,
    ) -> EventHandler[T] | Callable[[EventHandler[T]], EventHandler[T]]:
        """Subscribe, optionally only to one resource or to a validated model."""

        def subscribe(callback: EventHandler[T]) -> EventHandler[T]:
            untyped = cast(EventHandler[HueEvent], callback)
            subscription = _Subscription(untyped, model, resource_id)
            self._subscriptions.setdefault(str(resource_type), []).append(subscription)
            return callback

        return subscribe if handler is None else subscribe(handler)

    def off[T: HueEvent](
        self,
        resource_type: EventResourceType,
        handler: EventHandler[T],
        *,
        model: type[HueEvent] | None = None,
        resource_id: UUID | None = None,
    ) -> None:
        """Remove one subscription matching the resource and optional model filter."""
        subscriptions = self._subscriptions.get(str(resource_type), [])
        for subscription in subscriptions:
            if (
                subscription.handler == handler
                and subscription.resource_id == resource_id
                and (model is None or subscription.model is model)
            ):
                subscriptions.remove(subscription)
                return

    def watch[T: HueEvent](
        self,
        resource_type: EventResourceType,
        model: type[T],
        *,
        resource_ids: Collection[UUID] | None,
        capacity: int,
    ) -> Watcher[T]:
        """Buffer matching events from now on, until the watcher ends."""
        watcher = Watcher(
            model,
            resource_type=str(resource_type),
            resource_ids=resource_ids,
            capacity=capacity,
            on_end=self._remove,
        )
        self._watchers = (*self._watchers, watcher)
        return watcher

    def open_watchers(self) -> None:
        for watcher in self._watchers:
            watcher.open()

    def close_watchers(self, error: Exception | None = None) -> None:
        """Raise the error after the buffered events, or discard them without one."""
        for watcher in self._watchers:
            watcher.end(error, discard=error is None)

    def offer(self, event: HueEvent) -> None:
        for watcher in self._watchers:
            watcher.offer(event)

    def has_handlers(self, event: HueEvent) -> bool:
        return bool(self._handlers(event))

    async def dispatch[T: HueEvent](self, event: T) -> T:
        handlers = self._handlers(event)
        if not handlers:
            return event
        with self._callbacks.enter():
            results = await asyncio.gather(
                *(handler(event) for handler in handlers),
                return_exceptions=True,
            )
        for result in results:
            if isinstance(result, Exception):
                logger.error("Handler failed for %s: %s", event.type, result)
        return event

    def _remove(self, ended: Subscription) -> None:
        self._watchers = tuple(
            watcher for watcher in self._watchers if watcher is not ended
        )

    def _handlers(self, event: HueEvent) -> list[EventHandler[HueEvent]]:
        subscriptions = (
            *self._subscriptions.get(str(event.type), ()),
            *self._subscriptions.get("*", ()),
        )
        return [item.handler for item in subscriptions if item.accepts(event)]
