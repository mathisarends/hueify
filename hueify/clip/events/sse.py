import logging
import ssl
from datetime import datetime
from typing import Any

import httpx2
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from hueify.clip.events.backoff import ReconnectPolicy
from hueify.clip.events.bus import EventBus
from hueify.clip.events.connection import StreamConnection
from hueify.clip.events.queue import EventQueue
from hueify.clip.models import BRIDGE_READ_CONTEXT, AnyHueEvent, HueEvent
from hueify.credentials import HueBridgeCredentials
from hueify.errors import StreamAuthenticationError

logger = logging.getLogger(__name__)

_EVENT_MESSAGES = TypeAdapter(list[Any])
_EVENT = TypeAdapter(AnyHueEvent)


class _EventContainer(BaseModel):
    data: list[Any] = Field(default_factory=list)
    type: str | None = None
    creationtime: datetime | None = None


class _BorrowedTransport(httpx2.AsyncBaseTransport):
    """Outlives the short HTTP client of each connection; its owner closes it."""

    def __init__(self, transport: httpx2.AsyncBaseTransport) -> None:
        self._transport = transport

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        return await self._transport.handle_async_request(request)


_REJECTED_KEY_STATUS = frozenset({401, 403})


class ServerSentEventStream:
    """A single connection to the bridge event stream.

    Consuming ends when the bridge closes the stream or the connection breaks;
    recovering from that belongs to the caller.
    """

    def __init__(
        self,
        credentials: HueBridgeCredentials,
        event_bus: EventBus | EventQueue,
        connection: StreamConnection,
        policy: ReconnectPolicy,
        *,
        verify_ssl: bool | ssl.SSLContext = False,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        self._credentials = credentials
        self._event_bus = event_bus
        self._connection = connection
        self._verify_ssl = verify_ssl
        self._transport = None if transport is None else _BorrowedTransport(transport)
        self._url = f"https://{credentials.hue_bridge_ip}/eventstream/clip/v2"
        self._timeout = httpx2.Timeout(
            connect=policy.connect_timeout_seconds,
            read=policy.read_timeout_seconds,
            write=policy.connect_timeout_seconds,
            pool=policy.connect_timeout_seconds,
        )
        self._last_event_id: str | None = None

    async def run_once(self) -> None:
        """Consume events until the stream ends; raises when the connection fails."""
        logger.info("Connecting to event stream at %s", self._credentials.hue_bridge_ip)
        received_event = False

        try:
            async with (
                httpx2.AsyncClient(
                    verify=self._verify_ssl,
                    timeout=self._timeout,
                    transport=self._transport,
                ) as client,
                client.sse(self._url, headers=self._request_headers()) as event_source,
            ):
                _raise_for_status(event_source.response)
                _raise_for_content_type(event_source.response)
                await self._connection.opened()
                logger.info("Connected to event stream")

                async for sse in event_source:
                    received_event = True
                    self._connection.record_event()
                    if sse.id:
                        resumable = _fits_in_header(sse.id)
                        self._last_event_id = sse.id if resumable else None
                    await self._handle_sse(sse)
        except httpx2.HTTPStatusError as error:
            # A rejected resume request may need a fresh subscription. Network
            # failures and server outages do not invalidate the last event ID.
            if not received_event and error.response.status_code == 400:
                self._last_event_id = None
            raise

    def _request_headers(self) -> dict[str, str]:
        headers = {"hue-application-key": self._credentials.hue_app_key}
        if self._last_event_id is not None:
            # Standard SSE resume. The bridge replays its short buffer, which
            # closes brief gaps but never guarantees a complete history.
            headers["Last-Event-ID"] = self._last_event_id
        return headers

    async def _handle_sse(self, sse: httpx2.ServerSentEvent) -> None:
        try:
            messages = _EVENT_MESSAGES.validate_json(sse.data)
        except ValidationError as error:
            logger.warning(f"Failed to parse SSE payload: {error}")
            return

        for raw_message in messages:
            try:
                message = _EventContainer.model_validate(raw_message)
            except ValidationError as error:
                logger.warning("Failed to parse SSE container: %s", error)
                continue
            for raw_event in message.data:
                try:
                    event = _EVENT.validate_python(
                        raw_event, extra="allow", context=BRIDGE_READ_CONTEXT
                    )
                except ValidationError as error:
                    logger.warning("Failed to parse SSE event: %s", error)
                    continue
                event.operation = message.type
                event.creationtime = message.creationtime
                await self._dispatch(event)

    async def _dispatch(self, event: HueEvent) -> None:
        try:
            await self._event_bus.dispatch(event)
        except Exception:
            # A handler failure must not discard the rest of this SSE message.
            logger.exception("Error processing event")


def _fits_in_header(event_id: str) -> bool:
    """The HTTP client refuses other IDs, which would fail every reconnect."""
    return (
        event_id.isascii() and event_id.isprintable() and event_id == event_id.strip()
    )


def _raise_for_status(response: httpx2.Response) -> None:
    if response.status_code in _REJECTED_KEY_STATUS:
        raise StreamAuthenticationError(
            f"The bridge rejected the application key (HTTP {response.status_code})"
        )
    response.raise_for_status()


def _raise_for_content_type(response: httpx2.Response) -> None:
    """Validate the response before reporting the stream as connected."""
    content_type = response.headers.get("content-type", "").partition(";")[0].strip()
    if content_type.lower() != "text/event-stream":
        raise httpx2.SSEError(
            f"Expected response with content type 'text/event-stream', "
            f"got {content_type!r}"
        )
