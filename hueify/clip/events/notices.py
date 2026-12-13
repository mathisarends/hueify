from collections.abc import Callable

from hueify.clip.events.subscription import Subscription
from hueify.clip.events.watch import Watch

_MAX_PENDING = 16


class Notices[T]:
    """Diagnostics from Hueify itself, for any number of watches.

    Watching them neither opens a connection nor waits for one. A consumer that
    falls behind misses the oldest notices and always gets the latest.
    """

    def __init__(self) -> None:
        self._subscriptions: tuple[Subscription[T], ...] = ()
        self._closed = False

    def watch(self, *, current: Callable[[], T] | None = None) -> Watch[T]:
        """Follow the notices, beginning with the ``current`` one if there is any."""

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
        """End every watch after the notices it has yet to read."""
        self._closed = True
        for subscription in self._subscriptions:
            subscription.end()

    def _remove(self, ended: Subscription[T]) -> None:
        self._subscriptions = tuple(
            subscription
            for subscription in self._subscriptions
            if subscription is not ended
        )
