from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum, auto
from types import TracebackType
from typing import TYPE_CHECKING, Self
from uuid import UUID

from hueify.clip import ClipClient, RetryEvent
from hueify.clip.events import HandshakePhase
from hueify.clip.models import (
    EntertainmentChannel,
    EntertainmentConfiguration,
    EntertainmentConfigurationUpdate,
    StreamAction,
    StreamingStatus,
)
from hueify.color import ColorLike
from hueify.entertainment.protocol import Frame
from hueify.entertainment.source import Renderer, Tick, as_renderer
from hueify.errors import (
    AuthenticationError,
    BridgeError,
    EntertainmentError,
    MissingCredentialsError,
    MissingDependencyError,
    ResourceNotFoundError,
)
from hueify.handles import single, translated_errors, write

if TYPE_CHECKING:
    from hueify.entertainment.dtls import DtlsPskConnection

logger = logging.getLogger(__name__)

DEFAULT_RATE = 50

MIN_RATE = 1
MAX_RATE = 60

_ROLLBACK_SECONDS = 10.0


class _Claim(Enum):
    """What this session may still hold on the bridge."""

    NONE = auto()
    UNCONFIRMED = auto()
    HELD = auto()


@dataclass(frozen=True, slots=True)
class StreamStats:
    frames_sent: int
    late_frames: int
    started_at: datetime | None
    rate: int


class EntertainmentStream:
    """A fixed-rate streaming session for one entertainment area."""

    def __init__(
        self, clip: ClipClient, area_id: UUID, *, rate: int = DEFAULT_RATE
    ) -> None:
        _validate_rate(rate)
        if clip.credentials.hue_client_key is None:
            raise MissingCredentialsError(_MISSING_CLIENT_KEY_MESSAGE)

        self._clip = clip
        self._area_id = area_id
        self._rate = rate

        self._claim = _Claim.NONE
        self._area: EntertainmentConfiguration | None = None
        self._frame: Frame | None = None
        self._connection: DtlsPskConnection | None = None
        self._sender: asyncio.Task[None] | None = None
        self._render: Callable[[Frame, Tick], None] | None = None
        self._started_at: datetime | None = None
        self._error: Exception | None = None
        self._frames_sent = 0
        self._late_frames = 0
        self._lifecycle_lock = asyncio.Lock()

    async def __aenter__(self) -> Self:
        return await self.open()

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        await self.close()

    @property
    def area(self) -> EntertainmentConfiguration:
        """The configuration from just before the start. Its status is not updated."""
        if self._area is None or self._frame is None:
            raise EntertainmentError("The stream is not open")
        return self._area

    @property
    def channels(self) -> tuple[EntertainmentChannel, ...]:
        return tuple(self.area.channels)

    @property
    def frame(self) -> Frame:
        """The next frame. Raises once the sender has failed."""
        if self._error is not None:
            raise EntertainmentError(
                f"The stream stopped sending: {self._error}"
            ) from self._error
        if self._frame is None:
            raise EntertainmentError("The stream is not open")
        return self._frame

    @property
    def rate(self) -> int:
        return self._rate

    @property
    def sending(self) -> bool:
        return self._sender is not None and not self._sender.done()

    @property
    def error(self) -> Exception | None:
        """The failure that stopped the sender, preserved after closing."""
        return self._error

    @property
    def stats(self) -> StreamStats:
        return StreamStats(
            frames_sent=self._frames_sent,
            late_frames=self._late_frames,
            started_at=self._started_at,
            rate=self._rate,
        )

    def set(
        self, channel_id: int, color: ColorLike, *, brightness_fraction: float = 1.0
    ) -> None:
        self.frame.set(channel_id, color, brightness_fraction=brightness_fraction)

    def set_all(self, color: ColorLike, *, brightness_fraction: float = 1.0) -> None:
        self.frame.set_all(color, brightness_fraction=brightness_fraction)

    async def open(self) -> Self:
        """Take the area over and start sending; calling twice is harmless."""
        async with self._lifecycle_lock:
            return await self._open()

    async def close(self) -> None:
        """Stop sending and release the area, raising if release is unconfirmed.

        Call again to retry a failed release. Once release is confirmed, later
        calls have no effect.
        """
        async with self._lifecycle_lock:
            await self._close()

    async def run(self, source: Renderer) -> None:
        """Let ``source`` paint frames until the stream stops, one source at a time."""
        render = as_renderer(source)
        if not self.sending:
            await self.wait_closed()
            raise EntertainmentError("The stream is not open")
        if self._render is not None:
            raise EntertainmentError("Another source is already painting the frames")
        self._render = render
        try:
            await self.wait_closed()
        finally:
            # A reopened stream may already have a source of its own.
            if self._render is render:
                self._render = None

    async def wait_closed(self) -> None:
        """Wait for the sender and re-raise its failure, even after close()."""
        sender = self._sender
        if sender is not None:
            try:
                await asyncio.shield(sender)
            except asyncio.CancelledError:
                if not sender.cancelled():
                    raise
        if self._error is not None:
            raise self._error

    async def _open(self) -> Self:
        if self.sending:
            return self

        self._clip.adopt(self)
        await self._close()
        connection_type = _dtls_connection()
        area = await single(self._clip.entertainment.get(self._area_id))
        frame = Frame(channel.channel_id for channel in area.channels)
        credentials = self._clip.credentials
        try:
            await self._claim_area()
            self._connection = await connection_type.connect(
                credentials.hue_bridge_ip,
                credentials.hue_app_key,
                str(credentials.hue_client_key),
                on_retry=self._report_retry,
            )
        except BaseException as error:
            try:
                async with asyncio.timeout(_ROLLBACK_SECONDS):
                    await self._release_area()
            except Exception as release_error:
                # A cleanup failure must leave the original connection error intact.
                reason = str(release_error) or type(release_error).__name__
                error.add_note(f"Could not release entertainment area: {reason}")
            raise

        self._area = area
        self._frame = frame
        self._started_at = datetime.now(UTC)
        self._error = None
        self._frames_sent = 0
        self._late_frames = 0
        self._sender = asyncio.create_task(self._send_frames())
        return self

    async def _close(self) -> None:
        await self._stop_sender()

        if self._connection is not None:
            self._connection.close()
            self._connection = None

        self._area = None
        self._frame = None
        await self._release_area()

    async def _send_frames(self) -> None:
        try:
            await self._send_frames_forever()
        except asyncio.CancelledError:
            raise
        except Exception as error:
            self._error = error
            logger.warning("The entertainment stream stopped sending: %s", error)
            raise

    async def _send_frames_forever(self) -> None:
        """Use absolute deadlines so rendering time does not accumulate."""
        assert self._connection is not None

        loop = asyncio.get_running_loop()
        interval = 1 / self._rate
        area_id = self.area.id
        frame = self.frame

        started = loop.time()
        previous = started
        deadline = started + interval
        sequence = 0

        while True:
            await asyncio.sleep(deadline - loop.time())
            now = loop.time()

            if self._render is not None:
                self._render(frame, Tick(sequence, now - started, now - previous))

            self._connection.send(frame.encode(area_id, sequence))
            self._frames_sent += 1
            sequence += 1
            previous = now

            deadline += interval
            if deadline <= now:
                self._late_frames += 1
                deadline = now + interval

    async def _request(self, action: StreamAction) -> None:
        update = EntertainmentConfigurationUpdate(action=action)
        await write(self._clip.entertainment.update(self._area_id, update))

    def _report_retry(self, phase: HandshakePhase, attempt: int, limit: int) -> None:
        self._clip.events.report_retry(
            RetryEvent(
                source="entertainment",
                phase=phase,
                area_id=self._area_id,
                attempt=attempt,
                max_retries=limit,
                delay_seconds=0.0,
            )
        )

    async def _stop_sender(self) -> None:
        if self._sender is None:
            return
        self._sender.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await self._sender
        self._sender = None
        self._render = None

    async def _claim_area(self) -> None:
        self._claim = _Claim.UNCONFIRMED
        try:
            await self._request(StreamAction.START)
        except BridgeError as error:
            self._claim = _Claim.NONE
            raise EntertainmentError(
                f"Could not start entertainment area: {error}"
            ) from error
        except (AuthenticationError, ResourceNotFoundError):
            self._claim = _Claim.NONE
            raise
        self._claim = _Claim.HELD

    async def _release_area(self) -> None:
        if self._claim is _Claim.NONE:
            return
        if self._claim is _Claim.UNCONFIRMED and not await self._is_streamer():
            self._claim = _Claim.NONE
            return
        try:
            await self._request(StreamAction.STOP)
        except (BridgeError, AuthenticationError, ResourceNotFoundError):
            # The bridge may have released the area before receiving our stop.
            # Preserve the stop error if a fresh read cannot confirm that.
            status = None
            with contextlib.suppress(Exception):
                area = await single(self._clip.entertainment.get(self._area_id))
                status = area.status
            if status != StreamingStatus.INACTIVE:
                raise
        self._claim = _Claim.NONE

    async def _is_streamer(self) -> bool:
        """Whether a start without an answer gave the area to this application.

        Stopping an area blindly could end the stream of another application.
        """
        area = await single(self._clip.entertainment.get(self._area_id))
        if area.status == StreamingStatus.INACTIVE:
            return False
        with translated_errors():
            application_id = await self._clip.application_id()
        if area.active_streamer is None or application_id is None:
            raise EntertainmentError(
                "The bridge did not answer the start and does not say which "
                "application is streaming to the area now"
            )
        return str(area.active_streamer.rid) == application_id


def _validate_rate(rate: int) -> None:
    if not MIN_RATE <= rate <= MAX_RATE:
        raise ValueError(
            f"A stream runs at {MIN_RATE} to {MAX_RATE} frames per second, got {rate}"
        )


def _dtls_connection() -> type[DtlsPskConnection]:
    try:
        from hueify.entertainment.dtls import DtlsPskConnection
    except ImportError as error:
        raise MissingDependencyError(
            "Entertainment streaming needs the DTLS support of the optional "
            "entertainment extra: pip install 'hueify[entertainment]'"
        ) from error
    return DtlsPskConnection


_MISSING_CLIENT_KEY_MESSAGE = (
    "No Hue client key found, and entertainment streaming cannot work without "
    "one.\n"
    "The bridge only hands it out while registering an application. Call "
    "`hueify.onboarding.setup()` and set HUE_CLIENT_KEY from its output, or pass "
    "client_key to Hue() directly."
)
