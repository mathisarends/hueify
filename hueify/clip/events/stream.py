import asyncio
import logging
import ssl
import time
from collections.abc import Awaitable, Callable, Collection
from datetime import datetime
from typing import overload
from uuid import UUID
from warnings import deprecated

import httpx2

from hueify.clip.events.backoff import Backoff, ReconnectPolicy
from hueify.clip.events.bus import EventBus, EventHandler, EventResourceType
from hueify.clip.events.connection import (
    ConnectionHandler,
    ConnectionStatus,
    StreamConnection,
)
from hueify.clip.events.notices import Notices
from hueify.clip.events.queue import DEFAULT_EVENT_QUEUE_SIZE, EventQueue
from hueify.clip.events.retry import RetryEvent, RetryHandler, RetrySubscriptions
from hueify.clip.events.sse import ServerSentEventStream
from hueify.clip.events.watch import Watch
from hueify.clip.events.watcher import Watcher
from hueify.clip.models import HueEvent
from hueify.credentials import HueBridgeCredentials
from hueify.errors import StreamAuthenticationError

logger = logging.getLogger(__name__)

type _ResourceIds = Collection[UUID] | Callable[[], Awaitable[Collection[UUID]]]

# How long a connection handler may hold up an explicit stop.
DISCONNECT_GRACE_SECONDS = 5.0


class EventStream:
    """Self-healing event stream that follows the configured retry policy.

    The stream keeps reconnecting through every failure except a rejected
    application key, until it is stopped or the policy's ``max_retries`` runs
    out. Reconnecting cannot replay what the bridge sent while the connection was
    down, so an application that keeps its own copy of the bridge state should
    re-read that state whenever the connection comes back. ``verify_ssl``
    accepts a boolean or an SSL context for all connection attempts. A custom
    ``transport`` carries them all and stays open for its owner to close.
    """

    def __init__(
        self,
        credentials: HueBridgeCredentials,
        policy: ReconnectPolicy | None = None,
        *,
        queue_size: int = DEFAULT_EVENT_QUEUE_SIZE,
        verify_ssl: bool | ssl.SSLContext = False,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        self._policy = policy if policy is not None else ReconnectPolicy()
        self._retry_handlers = RetrySubscriptions()
        self._retry_notices: Notices[RetryEvent] = Notices()
        self._retries = 0
        self._bus = EventBus()
        self._queue = EventQueue(self._bus, queue_size)
        self._queue_size = queue_size
        self._closed = False
        self._connection = StreamConnection(on_open=self._record_recovery)
        self._stream = ServerSentEventStream(
            credentials,
            self._queue,
            self._connection,
            self._policy,
            verify_ssl=verify_ssl,
            transport=transport,
        )
        # The run that subscribers can join. Earlier ones may still be cleaning up.
        self._task: asyncio.Task[None] | None = None
        self._runs: set[asyncio.Task[None]] = set()
        self._last_error: Exception | None = None

    @property
    def running(self) -> bool:
        """Whether the stream is being supervised, connected or reconnecting."""
        return self._task is not None

    @property
    def connected(self) -> bool:
        """Whether the connection to the bridge is open right now."""
        return self._connection.connected

    @property
    def status(self) -> ConnectionStatus:
        return self._connection.status

    @property
    def last_event_at(self) -> datetime | None:
        return self._connection.last_event_at

    @property
    def pending_events(self) -> int:
        """Events waiting for deprecated callbacks, without the one being handled.

        The buffers of watches do not count. A watch reports its own overflow.
        """
        return self._queue.pending

    @property
    def last_error(self) -> Exception | None:
        """The latest failure in the current run, or ``None`` after recovery."""
        return None if self.connected else self._last_error

    @overload
    @deprecated("Iterate over watch() instead. Callbacks will be removed.")
    def on[T: HueEvent](
        self,
        resource_type: EventResourceType,
        handler: EventHandler[T],
        *,
        model: type[HueEvent] = HueEvent,
        resource_id: UUID | None = None,
    ) -> EventHandler[T]: ...

    @overload
    @deprecated("Iterate over watch() instead. Callbacks will be removed.")
    def on[T: HueEvent](
        self,
        resource_type: EventResourceType,
        handler: None = None,
        *,
        model: type[HueEvent] = HueEvent,
        resource_id: UUID | None = None,
    ) -> Callable[[EventHandler[T]], EventHandler[T]]: ...

    @deprecated("Iterate over watch() instead. Callbacks will be removed.")
    def on[T: HueEvent](
        self,
        resource_type: EventResourceType,
        handler: EventHandler[T] | None = None,
        *,
        model: type[HueEvent] = HueEvent,
        resource_id: UUID | None = None,
    ) -> EventHandler[T] | Callable[[EventHandler[T]], EventHandler[T]]:
        """Subscribe to a resource type, or to every type with ``"*"``.

        Works before the stream starts and does not start it. Pass
        ``resource_id`` to follow one resource.
        """
        return self._bus.on(
            resource_type, handler, model=model, resource_id=resource_id
        )

    @deprecated("Leave or close a watch() instead. Callbacks will be removed.")
    def off[T: HueEvent](
        self,
        resource_type: EventResourceType,
        handler: EventHandler[T],
        *,
        model: type[HueEvent] | None = None,
        resource_id: UUID | None = None,
    ) -> None:
        self._bus.off(resource_type, handler, model=model, resource_id=resource_id)

    @deprecated("Iterate over watch_connection() instead. Callbacks will be removed.")
    def on_connection_change(self, handler: ConnectionHandler) -> ConnectionHandler:
        """Register a handler for connection loss and recovery."""
        return self._connection.on_change(handler)

    @deprecated("Leave or close watch_connection(). Callbacks will be removed.")
    def off_connection_change(self, handler: ConnectionHandler) -> None:
        self._connection.off_change(handler)

    @deprecated("Iterate over watch_retries() instead. Callbacks will be removed.")
    def on_retry(self, handler: RetryHandler) -> RetryHandler:
        """Observe upcoming retries of this stream and of entertainment sessions."""
        return self._retry_handlers.subscribe(handler)

    @deprecated("Leave or close watch_retries(). Callbacks will be removed.")
    def off_retry(self, handler: RetryHandler) -> None:
        self._retry_handlers.unsubscribe(handler)

    def add_handler[T: HueEvent](
        self,
        resource_type: EventResourceType,
        handler: EventHandler[T],
        *,
        model: type[HueEvent],
        resource_id: UUID | None,
    ) -> EventHandler[T]:
        """Register and connect for the deprecated callbacks of handles."""
        self.ensure_started()
        return self._bus.on(
            resource_type, handler, model=model, resource_id=resource_id
        )

    def remove_handler[T: HueEvent](
        self,
        resource_type: EventResourceType,
        handler: EventHandler[T],
        *,
        model: type[HueEvent],
        resource_id: UUID | None,
    ) -> None:
        """Remove a callback that a handle registered."""
        self._bus.off(resource_type, handler, model=model, resource_id=resource_id)

    def report_retry(self, event: RetryEvent) -> None:
        """Tell everyone who observes retries, without waiting for them."""
        self._retry_notices.publish(event)
        self._retry_handlers.emit(event)

    def ensure_started(self) -> None:
        """Schedule the one supervisor that all subscribers share."""
        if self._closed:
            raise RuntimeError("Cannot subscribe after the client has closed")
        if self._task is None:
            loop = asyncio.get_running_loop()
            self._last_error = None
            self._connection.begin()
            self._task = loop.create_task(self._supervise(frozenset(self._runs)))
            self._runs.add(self._task)
            self._task.add_done_callback(self._forget)

    def watch[T: HueEvent](
        self,
        resource_type: EventResourceType,
        model: type[T],
        resource_id: UUID | _ResourceIds | None = None,
    ) -> Watch[T]:
        """Follow a resource type, optionally only one resource or several.

        Subscribing starts the stream. ``async with`` also waits until it is
        connected. IDs that need a lookup can come from an async function, which
        runs once per watch. A slow consumer never stalls the others.
        """

        async def subscribe() -> Watcher[T]:
            ids = await _resolve(resource_id)
            self.ensure_started()
            watcher = self._bus.watch(
                resource_type, model, resource_ids=ids, capacity=self._queue_size
            )
            if self.connected:
                watcher.open()
            return watcher

        return Watch(subscribe)

    def watch_connection(self) -> Watch[ConnectionStatus]:
        """Follow the connection, beginning with its current status.

        This neither starts the stream nor ends with ``stop()``, so one watch sees
        the startup, every reconnect and a later restart. Only closing the client
        ends it. A consumer that falls behind misses the oldest changes.
        """
        return self._connection.watch()

    def watch_retries(self) -> Watch[RetryEvent]:
        """Follow upcoming retries of this stream and of entertainment sessions.

        Like ``watch_connection()``, this works without a running stream.
        """
        return self._retry_notices.watch()

    async def start(self, timeout_seconds: float | None = None) -> None:
        """Start listening in the background; calling twice is harmless.

        Returns as soon as the stream is supervised. Pass a timeout to wait for
        the first connection or a terminal failure. The timeout only bounds
        the wait, so retryable failures still reconnect in the background.
        """
        running = self.running
        self.ensure_started()
        if not running:
            await asyncio.sleep(0)

        if timeout_seconds is None or await self.wait_connected(timeout_seconds):
            return
        if self._last_error is not None:
            raise self._last_error
        raise TimeoutError(f"The bridge did not answer within {timeout_seconds}s")

    async def wait_connected(self, timeout_seconds: float | None = None) -> bool:
        """Return False on timeout or if this run ends before connecting."""
        return await self._connection.wait_connected(timeout_seconds)

    async def stop(self) -> None:
        """Stop and await cleanup; callbacks only request their own shutdown."""
        runs = tuple(self._runs)
        for run in runs:
            if not run.cancelling():
                run.cancel()
        self._end_run()
        if runs and not (self._bus.in_handler or self._connection.in_handler):
            await asyncio.wait(runs)

    async def close(self) -> None:
        """Permanently stop the stream when its owning client closes."""
        self._closed = True
        try:
            await self.stop()
        finally:
            self._connection.close_watches()
            self._retry_notices.close()
            await self._retry_handlers.close()

    def _end_run(self, error: Exception | None = None) -> None:
        """Release iterators and connection waiters, and let the next run begin."""
        self._task = None
        self._connection.finish()
        self._bus.close_watchers(error)

    def _forget(self, run: asyncio.Task[None]) -> None:
        self._runs.discard(run)
        if self._task is run:
            # Cancelled from outside, for example by a closing event loop.
            self._end_run()

    async def _supervise(self, earlier: frozenset[asyncio.Task[None]]) -> None:
        if earlier:
            await asyncio.wait(earlier)
        dispatcher = asyncio.create_task(self._queue.run())
        try:
            error = await self._run_until_failure()
            self._last_error = error
            self._end_run(error)
            await self._queue.join()
        finally:
            # Event and connection handlers may wait for each other's cleanup.
            dispatcher.cancel()
            farewell = asyncio.create_task(self._announce_stop())
            await asyncio.wait((dispatcher, farewell))
            self._queue.clear()

    async def _announce_stop(self) -> None:
        try:
            async with asyncio.timeout(DISCONNECT_GRACE_SECONDS):
                await self._connection.closed()
        except TimeoutError:
            logger.warning("Cancelled a connection handler that held up the stop")

    async def _run_until_failure(self) -> Exception:
        try:
            return await self._reconnect()
        except StreamAuthenticationError as error:
            logger.error("Event stream stopped: %s", error)
            return error
        except Exception as error:
            # Report even unexpected supervisor failures to callers awaiting startup.
            logger.exception("Event stream supervisor stopped unexpectedly")
            return error

    async def _reconnect(self) -> Exception:
        backoff = Backoff(self._policy)
        self._retries = 0
        limit = self._policy.max_retries

        while True:
            started = time.monotonic()
            went_quiet = await self._run_connection()
            await self._connection.closed()

            if time.monotonic() - started >= self._policy.healthy_after:
                backoff.reset()
            if went_quiet:
                # Nothing failed, so reopen at once: waiting would only widen
                # the gap in which the bridge has nobody to send events to.
                continue
            if limit is not None and self._retries >= limit:
                logger.info("Event stream stopped after %d retries", limit)
                return self._last_error or ConnectionError(
                    f"Event stream disconnected and exhausted its {limit} retries"
                )

            delay = backoff.next_delay()
            self._retries += 1
            self.report_retry(
                RetryEvent(
                    source="sse",
                    attempt=self._retries,
                    max_retries=limit,
                    delay_seconds=delay,
                )
            )
            logger.info("Reconnecting to the event stream in %.1fs", delay)
            await asyncio.sleep(delay)

    async def _run_connection(self) -> bool:
        """Run one connection to its end and report whether it merely went quiet.

        Only a rejected application key propagates. Every other failure is
        recorded and left to the reconnect loop, because a stream that is meant
        to listen for months must not end on an error nobody anticipated.
        """
        try:
            await self._stream.run_once()
            logger.info("Event stream closed by the bridge")
        except StreamAuthenticationError:
            raise
        except httpx2.ReadTimeout as error:
            if self._connection.connected:
                # The bridge only speaks when something changes, so silence on
                # an open stream says nothing about its health. Reconnecting is
                # how a dead socket gets noticed.
                logger.debug(
                    "No data for %.0fs, reconnecting", self._policy.read_timeout_seconds
                )
                return True
            self._record_failure(error)
        except Exception as error:
            # Only rejected credentials are terminal. Retry even unknown bridge failures.
            self._record_failure(error)
        return False

    def _record_failure(self, error: Exception) -> None:
        self._last_error = error
        if isinstance(error, httpx2.HTTPError):
            logger.warning("Event stream connection lost: %s", error)
        else:
            logger.error("Event stream failed unexpectedly", exc_info=error)

    async def _record_recovery(self, announce: Callable[[], Awaitable[None]]) -> None:
        self._last_error = None
        self._retries = 0
        self._bus.open_watchers()
        await self._queue.announce_recovery(announce)


async def _resolve(
    resource_id: UUID | _ResourceIds | None,
) -> Collection[UUID] | None:
    if isinstance(resource_id, UUID):
        return {resource_id}
    if resource_id is None or isinstance(resource_id, Collection):
        return resource_id
    return await resource_id()
