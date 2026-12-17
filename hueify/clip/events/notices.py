from collections.abc import Callable

from hueify.clip.events.subscription import Subscription
from hueify.clip.events.watch import Watch

_MAX_PENDING = 16


class Notices[T]:
    def __init__(self) -> None:
        self._subscriptions: tuple[Subscription[T], ...] = ()
        self._closed = False

    def watch(self, *, current: Callable[[], T] | None = None) -> Watch[T]:
        async def subscribe() -> Subscription[T]:
            if self._closed:
                raise RuntimeError("Cannot subscribe after the client has closed")
            subscription = Subscription[T](_MAX_PENDING, on_end=self._remove)
            if current is not None:
                notice = current()
                subscription.offer(notice)
            self._subscriptions = (*self._subscriptions, subscription)
            subscription.open()
            return subscription

        return Watch(subscribe)

    def publish(self, notice: T) -> None:
        for subscription in self._subscriptions:
            subscription.offer(notice)

    def close(self) -> None:
        self._closed = True
        for subscription in self._subscriptions:
            subscription.end()

    def _remove(self, ended: Subscription[T]) -> None:
        self._subscriptions = tuple(
            subscription
            for subscription in self._subscriptions
            if subscription is not ended
        )
