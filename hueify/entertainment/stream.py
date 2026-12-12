from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from types import TracebackType
from typing import TYPE_CHECKING, Self

import httpx2

from hueify.clip import (
    EntertainmentChannel,
    EntertainmentConfiguration,
    StreamingStatus,
)
from hueify.clip.events import HandshakePhase, RetryEmitter, RetryEvent
from hueify.color import ColorLike
from hueify.credentials import HueBridgeCredentials
from hueify.entertainment.protocol import Frame
from hueify.entertainment.source import Renderer, Tick, as_renderer
from hueify.errors import (
    BridgeError,
    EntertainmentError,
    MissingCredentialsError,
    MissingDependencyError,
)
from hueify.resources import ResourceId

if TYPE_CHECKING:
    from hueify.entertainment.dtls import DtlsPskConnection
    from hueify.entertainment.namespace import EntertainmentNamespace

logger = logging.getLogger(__name__)

DEFAULT_RATE = 50

MIN_RATE = 1
MAX_RATE = 60


@dataclass(frozen=True, slots=True)
class StreamStats:
    frames_sent: int
    late_frames: int
    started_at: datetime | None
    rate: int


class EntertainmentStream:
    """A fixed-rate streaming session for one entertainment area."""

    def __init__(
        self,
        area: EntertainmentConfiguration | ResourceId,
        areas: EntertainmentNamespace,
        credentials: HueBridgeCredentials,
        rate: int = DEFAULT_RATE,
        *,
        emit_retry: RetryEmitter | None = None,
    ) -> None:
        _validate_rate(rate)
        if credentials.hue_client_key is None:
            raise MissingCredentialsError(_MISSING_CLIENT_KEY_MESSAGE)

        self._requested_area = area
        self._areas = areas
        self._credentials = credentials
        self._rate = rate
        self._emit_retry = emit_retry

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
        if self._area is None or self._frame is None:
            raise EntertainmentError("The stream is not open")
        return self._area

    @property
    def channels(self) -> tuple[EntertainmentChannel, ...]:
        return tuple(self.area.channels)

    @property
    def frame(self) -> Frame:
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
        """Let ``source`` paint frames until the stream stops."""
        self._render = as_renderer(source)
        try:
            await self.wait_closed()
        finally:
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

        await self._close()
        connection_type = _dtls_connection()
        area = await self._resolve_area()
        frame = Frame(channel.channel_id for channel in area.channels)
        response = await self._areas.start(area.id)
        try:
            response.raise_for_errors()
        except BridgeError as error:
            raise EntertainmentError(
                f"Could not start entertainment area: {error}"
            ) from error
        self._area = area

        def report_retry(phase: HandshakePhase, attempt: int, limit: int) -> None:
            if self._emit_retry is not None:
                self._emit_retry(
                    RetryEvent(
                        source="entertainment",
                        phase=phase,
                        area_id=area.id,
                        attempt=attempt,
                        max_retries=limit,
                        delay_seconds=0.0,
                    )
                )

        try:
            self._connection = await connection_type.connect(
                self._credentials.hue_bridge_ip,
                self._credentials.hue_app_key,
                str(self._credentials.hue_client_key),
                on_retry=report_retry,
            )
        except BaseException as error:
            try:
                await self._release_area()
            except Exception as release_error:
                # A cleanup failure must leave the original connection error intact.
                error.add_note(f"Could not release entertainment area: {release_error}")
            raise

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

    async def _resolve_area(self) -> EntertainmentConfiguration:
        if isinstance(self._requested_area, EntertainmentConfiguration):
            return self._requested_area
        return await self._areas.get_one(self._requested_area)

    async def _stop_sender(self) -> None:
        if self._sender is None:
            return
        self._sender.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await self._sender
        self._sender = None

    async def _release_area(self) -> None:
        if self._area is None:
            return
        area_id = self._area.id
        try:
            response = await self._areas.stop(area_id)
            response.raise_for_errors()
        except (BridgeError, httpx2.HTTPStatusError):
            # The bridge may have released the area before receiving our stop.
            # Preserve the stop error if a fresh read cannot confirm that.
            status = None
            with contextlib.suppress(Exception):
                status = (await self._areas.get_one(area_id)).status
            if status != StreamingStatus.INACTIVE:
                raise
        self._area = None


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
    "client_key to Hueify() directly."
)
