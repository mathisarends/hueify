import logging
import ssl
from datetime import datetime
from typing import Any

import httpx
from httpx_sse import ServerSentEvent, SSEError, aconnect_sse
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from hueify.credentials import HueBridgeCredentials
from hueify.errors import StreamAuthenticationError
from hueify.models import AnyHueEvent, HueEvent
from hueify.models.base import _BRIDGE_READ_CONTEXT
from hueify.sse.bus import EventBus
from hueify.sse.connection import StreamConnection
from hueify.sse.queue import EventQueue
from hueify.sse.retry import ReconnectPolicy

logger = logging.getLogger(__name__)

_EVENT_MESSAGES = TypeAdapter(list[Any])
_EVENT = TypeAdapter(AnyHueEvent)


class _EventContainer(BaseModel):
    data: list[Any] = Field(default_factory=list)
    type: str | None = None
    creationtime: datetime | None = None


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
    ) -> None:
        self._credentials = credentials
        self._event_bus = event_bus
        self._connection = connection
        self._verify_ssl = verify_ssl
        self._url = f"https://{credentials.hue_bridge_ip}/eventstream/clip/v2"
        self._timeout = httpx.Timeout(
            connect=policy.connect_timeout,
            read=policy.read_timeout,
            write=policy.connect_timeout,
            pool=policy.connect_timeout,
        )
        self._last_event_id: str | None = None

    async def run_once(self) -> None:
        """Consume events until the stream ends; raises when the connection fails."""
        logger.info("Connecting to event stream at %s", self._credentials.hue_bridge_ip)
        received_event = False

        try:
            async with (
                httpx.AsyncClient(
                    verify=self._verify_ssl, timeout=self._timeout
                ) as client,
                aconnect_sse(
                    client=client,
                    method="GET",
                    url=self._url,
                    headers=self._request_headers(),
                ) as event_source,
            ):
                _raise_for_status(event_source.response)
                _raise_for_content_type(event_source.response)
                await self._connection.opened()
                logger.info("Connected to event stream")

                async for sse in event_source.aiter_sse():
                    received_event = True
                    self._connection.record_event()
                    self._last_event_id = sse.id or self._last_event_id
                    await self._handle_sse(sse)
        except httpx.HTTPStatusError as error:
            # A rejected resume request may need a fresh subscription. Network
            # failures and server outages do not invalidate the last event ID.
            if not received_event and error.response.status_code == 400:
                self._last_event_id = None
            raise

    def _request_headers(self) -> dict[str, str]:
        headers = {
            "hue-application-key": self._credentials.hue_app_key,
            "Accept": "text/event-stream",
        }
        if self._last_event_id is not None:
            # Standard SSE resume. The bridge replays its short buffer, which
            # closes brief gaps but never guarantees a complete history.
            headers["Last-Event-ID"] = self._last_event_id
        return headers

    async def _handle_sse(self, sse: ServerSentEvent) -> None:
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
                        raw_event, extra="allow", context=_BRIDGE_READ_CONTEXT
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
        except Exception as e:
            logger.error(f"Error processing event: {e}", exc_info=True)


def _raise_for_status(response: httpx.Response) -> None:
    if response.status_code in _REJECTED_KEY_STATUS:
        raise StreamAuthenticationError(
            f"The bridge rejected the application key (HTTP {response.status_code})"
        )
    response.raise_for_status()


def _raise_for_content_type(response: httpx.Response) -> None:
    """Validate the response before reporting the stream as connected."""
    content_type = response.headers.get("content-type", "").partition(";")[0]
    if "text/event-stream" not in content_type:
        raise SSEError(
            "Expected response header Content-Type to contain 'text/event-stream', "
            f"got {content_type!r}"
        )
