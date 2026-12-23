import asyncio
import logging
import ssl
import time
from collections.abc import Awaitable, Callable, Collection
from datetime import datetime
from uuid import UUID

import httpx2

from hueify.clip.events.backoff import Backoff, ReconnectPolicy
from hueify.clip.events.bus import (
    DEFAULT_EVENT_QUEUE_SIZE,
    EventBus,
    EventResourceType,
)
from hueify.clip.events.connection import ConnectionStatus, StreamConnection
from hueify.clip.events.retry import RetryEvent
from hueify.clip.events.sse import ServerSentEventStream
from hueify.clip.events.watch import Watch
from hueify.clip.events.watcher import Watcher
from hueify.clip.models import HueEvent
from hueify.credentials import HueBridgeCredentials
from hueify.errors import StreamAuthenticationError

logger = logging.getLogger(__name__)

type _ResourceIds = Collection[UUID] | Callable[[], Awaitable[Collection[UUID]]]


class EventStream:
    def __init__(
        self,
        credentials: HueBridgeCredentials,
        policy: ReconnectPolicy | None = None,
        *,
        queue_size: int = DEFAULT_EVENT_QUEUE_SIZE,
        verify_ssl: bool | ssl.SSLContext = False,
        transport: httpx2.AsyncBaseTransport | None = None,
        client: httpx2.AsyncClient | None = None,
    ) -> None:
        self._policy = policy if policy is not None else ReconnectPolicy()
        self._retries = 0
        self._bus = EventBus(queue_size)
        self._closed = False
        self._connection = StreamConnection(on_open=self._record_recovery)
        self._stream = ServerSentEventStream(
            credentials,
            self._bus,
            self._connection,
            self._policy,
            verify_ssl=verify_ssl,
            transport=transport,
            client=client,
        )
        self._current_run: asyncio.Task[None] | None = None
        self._runs: set[asyncio.Task[None]] = set()
        self._last_error: Exception | None = None

    @property
    def running(self) -> bool:
        return self._current_run is not None

    @property
    def connected(self) -> bool:
        return self._connection.connected

    @property
    def status(self) -> ConnectionStatus:
        return self._connection.status

    @property
    def last_event_at(self) -> datetime | None:
        return self._connection.last_event_at

    @property
    def pending_events(self) -> int:
        return self._bus.pending

    @property
    def last_error(self) -> Exception | None:
        return None if self.connected else self._last_error

    def report_retry(self, event: RetryEvent) -> None:
        self._connection.report_retry(event)

    def watch[T: HueEvent](
        self,
        resource_type: EventResourceType,
        model: type[T],
        resource_id: UUID | _ResourceIds | None = None,
    ) -> Watch[T]:
        async def subscribe() -> Watcher[T]:
            ids = await _resolve(resource_id)
            self._ensure_started()
            watcher = self._bus.watch(resource_type, model, resource_ids=ids)
            if self.connected:
                watcher.open()
            return watcher

        return Watch(subscribe)

    def watch_connection(self) -> Watch[ConnectionStatus]:
        return self._connection.watch()

    def watch_retries(self) -> Watch[RetryEvent]:
        return self._connection.watch_retries()

    async def start(self, timeout_seconds: float | None = None) -> None:
        running = self.running
        self._ensure_started()
        if not running:
            await asyncio.sleep(0)

        if timeout_seconds is None or await self.wait_connected(timeout_seconds):
            return
        if self._last_error is not None:
            raise self._last_error
        raise TimeoutError(f"The bridge did not answer within {timeout_seconds}s")

    async def wait_connected(self, timeout_seconds: float | None = None) -> bool:
        return await self._connection.wait_connected(timeout_seconds)

    async def close(self) -> None:
        self._closed = True
        try:
            await self.stop()
        finally:
            self._connection.close_watches()

    async def stop(self) -> None:
        runs = tuple(self._runs)
        for run in runs:
            if not run.cancelling():
                run.cancel()
        self._end_run()
        if runs:
            await asyncio.wait(runs)

    def _ensure_started(self) -> None:
        if self._closed:
            raise RuntimeError("Cannot subscribe after the client has closed")
        if self._current_run is None:
            loop = asyncio.get_running_loop()
            self._last_error = None
            self._connection.begin()
            self._current_run = loop.create_task(self._supervise(frozenset(self._runs)))
            self._runs.add(self._current_run)
            self._current_run.add_done_callback(self._forget)

    def _forget(self, run: asyncio.Task[None]) -> None:
        self._runs.discard(run)
        if self._current_run is run:
            self._end_run()

    async def _supervise(self, earlier: frozenset[asyncio.Task[None]]) -> None:
        if earlier:
            await asyncio.wait(earlier)
        error = await self._run_until_failure()
        self._last_error = error
        self._end_run(error)

    def _end_run(self, error: Exception | None = None) -> None:
        self._current_run = None
        self._connection.finish()
        self._bus.close_watchers(error)

    async def _run_until_failure(self) -> Exception:
        try:
            return await self._reconnect()
        except StreamAuthenticationError as error:
            logger.error("Event stream stopped: %s", error)
            return error
        except Exception as error:
            logger.exception("Event stream supervisor stopped unexpectedly")
            return error

    async def _reconnect(self) -> Exception:
        backoff = Backoff(self._policy)
        self._retries = 0
        limit = self._policy.max_retries

        while True:
            started = time.monotonic()
            went_quiet = await self._run_connection()
            self._connection.closed()

            if time.monotonic() - started >= self._policy.healthy_after:
                backoff.reset()
            if went_quiet:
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
        try:
            await self._stream.run_once()
            logger.info("Event stream closed by the bridge")
        except StreamAuthenticationError:
            raise
        except httpx2.ReadTimeout as error:
            if self._connection.connected:
                logger.debug(
                    "No data for %.0fs, reconnecting", self._policy.read_timeout_seconds
                )
                return True
            self._record_connection_loss(error)
        except httpx2.HTTPError as error:
            self._record_connection_loss(error)
        except Exception as error:
            self._last_error = error
            logger.exception("Event stream failed unexpectedly")
        return False

    def _record_connection_loss(self, error: httpx2.HTTPError) -> None:
        self._last_error = error
        logger.warning("Event stream connection lost: %s", error)

    def _record_recovery(self) -> None:
        self._last_error = None
        self._retries = 0
        self._bus.open_watchers()


async def _resolve(
    resource_id: UUID | _ResourceIds | None,
) -> Collection[UUID] | None:
    if isinstance(resource_id, UUID):
        return {resource_id}
    if resource_id is None or isinstance(resource_id, Collection):
        return resource_id
    return await resource_id()
