import asyncio
import logging
import ssl
import time
from collections.abc import AsyncGenerator, Callable
from datetime import datetime
from typing import overload
from uuid import UUID

import httpx2

from hueify.clip.events.backoff import Backoff, ReconnectPolicy
from hueify.clip.events.bus import EventBus, EventHandler, EventResourceType
from hueify.clip.events.connection import (
    ConnectionHandler,
    ConnectionStatus,
    StreamConnection,
)
from hueify.clip.events.queue import DEFAULT_EVENT_QUEUE_SIZE, EventQueue
from hueify.clip.events.retry import RetryEvent, RetryHandler, RetrySubscriptions
from hueify.clip.events.sse import ServerSentEventStream
from hueify.clip.models import HueEvent
from hueify.credentials import HueBridgeCredentials
from hueify.errors import EventOverflowError, StreamAuthenticationError

logger = logging.getLogger(__name__)

# How long a connection handler may hold up an explicit stop.
DISCONNECT_GRACE_SECONDS = 5.0


class EventStream:
    """Self-healing event stream that follows the configured retry policy.

    The stream keeps reconnecting through every failure except a rejected
    application key, until it is stopped or the policy's ``max_retries`` runs
    out. Reconnecting cannot replay what the bridge sent while the connection was
    down, so a handler that keeps its own copy of the bridge state should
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
        self._retries = 0
        self._bus = EventBus()
        self._queue = EventQueue(self._bus, queue_size)
        self._queue_size = queue_size
        self._closed = False
        self._connection = StreamConnection(before_open_notify=self._queue.join)
        self._stream = ServerSentEventStream(
            credentials,
            self._queue,
            self._connection,
            self._policy,
            verify_ssl=verify_ssl,
            transport=transport,
        )
        # The run that subscribers can join. Earlier ones may still be cleaning up.
        self._task: asyncio.Task[Exception | None] | None = None
        self._runs: set[asyncio.Task[Exception | None]] = set()
        self._last_error: Exception | None = None
        self._connection.on_change(self._clear_error_after_recovery)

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
        """Events waiting for handlers, excluding the event currently being handled."""
        return self._queue.pending

    @property
    def last_error(self) -> Exception | None:
        """The latest failure in the current run, or ``None`` after recovery."""
        return None if self.connected else self._last_error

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
        """Subscribe to a resource type, or to every type with ``"*"``.

        Works before the stream starts and does not start it. Pass
        ``resource_id`` to follow one resource.
        """
        return self._bus.on(
            resource_type, handler, model=model, resource_id=resource_id
        )

    def off[T: HueEvent](
        self,
        resource_type: EventResourceType,
        handler: EventHandler[T],
        *,
        model: type[HueEvent] | None = None,
        resource_id: UUID | None = None,
    ) -> None:
        self._bus.off(resource_type, handler, model=model, resource_id=resource_id)

    def on_connection_change(self, handler: ConnectionHandler) -> ConnectionHandler:
        """Register a handler for connection loss and recovery."""
        return self._connection.on_change(handler)

    def off_connection_change(self, handler: ConnectionHandler) -> None:
        self._connection.off_change(handler)

    def on_retry(self, handler: RetryHandler) -> RetryHandler:
        """Observe upcoming retries of this stream and of entertainment sessions."""
        return self._retry_handlers.subscribe(handler)

    def off_retry(self, handler: RetryHandler) -> None:
        self._retry_handlers.unsubscribe(handler)

    def report_retry(self, event: RetryEvent) -> None:
        """Tell the ``on_retry`` handlers without waiting for them."""
        self._retry_handlers.emit(event)

    def ensure_started(self) -> None:
        """Schedule one shared supervisor from a synchronous decorator."""
        self._supervisor()

    async def watch[T: HueEvent](
        self,
        resource_type: EventResourceType,
        model: type[T],
        resource_id: UUID | None = None,
    ) -> AsyncGenerator[T]:
        """Subscribe lazily. A slow iterator cannot stall other subscribers."""
        queue = asyncio.Queue[T](self._queue_size)
        overflow = False

        async def receive(event: T) -> None:
            nonlocal overflow
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                overflow = True
                queue.shutdown()
            except asyncio.QueueShutDown:
                return

        def finish(_: asyncio.Task[Exception | None]) -> None:
            queue.shutdown()

        task = self._supervisor()
        task.add_done_callback(finish)
        self.on(resource_type, receive, model=model, resource_id=resource_id)
        try:
            while True:
                try:
                    event = await queue.get()
                except asyncio.QueueShutDown:
                    break
                yield event
            if overflow:
                raise EventOverflowError(
                    "Watch buffer full. Read current state and resubscribe."
                )
            if not task.cancelled() and (error := task.result()) is not None:
                raise error
        finally:
            self.off(resource_type, receive, resource_id=resource_id)
            task.remove_done_callback(finish)
            queue.shutdown(immediate=True)

    async def start(self, timeout_seconds: float | None = None) -> None:
        """Start listening in the background; calling twice is harmless.

        Returns as soon as the stream is supervised. Pass a timeout to wait for
        the first connection or a terminal failure. The timeout only bounds
        the wait, so retryable failures still reconnect in the background.
        """
        running = self.running
        self._supervisor()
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
            await self._retry_handlers.close()

    def _supervisor(self) -> asyncio.Task[Exception | None]:
        if self._closed:
            raise RuntimeError("Cannot subscribe after the client has closed")
        if self._task is None:
            loop = asyncio.get_running_loop()
            self._last_error = None
            self._connection.begin()
            self._task = loop.create_task(self._supervise(frozenset(self._runs)))
            self._runs.add(self._task)
            self._task.add_done_callback(self._forget)
        return self._task

    def _end_run(self) -> None:
        """Release everyone waiting for a connection, and let the next run begin."""
        self._task = None
        self._connection.finish()

    def _forget(self, run: asyncio.Task[Exception | None]) -> None:
        self._runs.discard(run)
        if self._task is run:
            # Cancelled from outside, for example by a closing event loop.
            self._end_run()

    async def _supervise(
        self, earlier: frozenset[asyncio.Task[Exception | None]]
    ) -> Exception | None:
        if earlier:
            await asyncio.wait(earlier)
        dispatcher = asyncio.create_task(self._queue.run())
        try:
            error = await self._run_until_failure()
            self._last_error = error
            self._end_run()
            await self._queue.join()
            return error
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

    async def _clear_error_after_recovery(self, status: ConnectionStatus) -> None:
        if status.connected:
            self._last_error = None
            self._retries = 0
