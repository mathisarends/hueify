import asyncio
import json
import sys
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from functools import partial
from typing import Self
from unittest.mock import AsyncMock
from uuid import UUID

import httpx2
import pytest
import pytest_asyncio

from hueify import (
    BridgeConnectionError,
    BridgeError,
    EntertainmentError,
    EntertainmentStream,
    Hue,
    MissingCredentialsError,
    MissingDependencyError,
    RetryEvent,
    Tick,
)
from hueify.clip import ClipClient
from hueify.credentials import HueBridgeCredentials
from hueify.entertainment import MAX_RATE, Frame
from hueify.entertainment import dtls as dtls_module
from hueify.entertainment import stream as stream_module
from hueify.entertainment.dtls import DtlsPskConnection
from hueify.entertainment.protocol import HEADER_LENGTH, frame_length
from tests.entertainment.bridge import APP_KEY, CLIENT_KEY, FakeBridge

AREA_ID = UUID("a1b2c3d4-1111-2222-3333-444455556666")
BRIDGE_IP = "192.168.1.10"

SEQUENCE_BYTE = 11
CHANNELS_AT = HEADER_LENGTH + 36


OUR_ID = UUID(int=7)
OTHER_ID = UUID(int=8)

AREA = {
    "id": str(AREA_ID),
    "type": "entertainment_configuration",
    "metadata": {"name": "TV"},
    "configuration_type": "screen",
    "channels": [
        {"channel_id": 0, "position": {"x": -1.0, "y": 0.0, "z": 0.5}, "members": []},
        {"channel_id": 1, "position": {"x": 0.0, "y": 0.0, "z": 0.5}, "members": []},
    ],
}


@dataclass(slots=True)
class FakeArea:
    status: str | dict[str, str] | None = "inactive"
    reads: int = 0
    actions: list[str] = field(default_factory=list)
    rejections: dict[str, list[str | httpx2.RequestError]] = field(default_factory=dict)
    streamer: UUID | None = None
    lose_start_reply: bool = False

    def respond(self, request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/auth/v1":
            return httpx2.Response(200, headers={"hue-application-id": str(OUR_ID)})
        assert request.url.path.endswith(f"entertainment_configuration/{AREA_ID}")
        if request.method == "GET":
            self.reads += 1
            state = {**AREA, "status": self.status}
            if self.streamer is not None:
                state["active_streamer"] = {
                    "rid": str(self.streamer),
                    "rtype": "auth_v1",
                }
            return httpx2.Response(200, json={"data": [state]})
        action = json.loads(request.content)["action"]
        self.actions.append(action)
        if self.rejections.get(action):
            return self._reject(self.rejections[action].pop(0))
        self.status = "active" if action == "start" else "inactive"
        if action == "start" and self.lose_start_reply:
            raise httpx2.ReadTimeout("reply lost", request=request)
        return httpx2.Response(200, json={"data": []})

    @staticmethod
    def _reject(reason: str | httpx2.RequestError) -> httpx2.Response:
        if isinstance(reason, httpx2.RequestError):
            raise reason
        return httpx2.Response(200, json={"errors": [{"description": reason}]})


class FakeConnection:
    def __init__(self, fail_on_send: Exception | None = None) -> None:
        self.sent: list[bytes] = []
        self._frame_sent = asyncio.Event()
        self.closed = False
        self.connected_to: tuple[str, str, str] | None = None
        self._fail_on_send = fail_on_send

    def send(self, payload: bytes) -> None:
        if self._fail_on_send is not None:
            raise self._fail_on_send
        self.sent.append(payload)
        self._frame_sent.set()

    async def next_frame(self) -> bytes:
        self._frame_sent.clear()
        await asyncio.wait_for(self._frame_sent.wait(), timeout=1)
        return self.sent[-1]

    def close(self) -> None:
        self.closed = True


class FakeDtls:
    def __init__(self, connection: FakeConnection) -> None:
        self.connection = connection

    async def connect(
        self, host: str, identity: str, client_key: str, *, on_retry
    ) -> FakeConnection:
        self.connection.connected_to = (host, identity, client_key)
        return self.connection

    def install(self, monkeypatch: pytest.MonkeyPatch) -> Self:
        monkeypatch.setattr(dtls_module, "DtlsPskConnection", self)
        return self


class VirtualTimeAsyncio:
    def __init__(self) -> None:
        self._now = 0.0

    def __getattr__(self, name: str) -> object:
        return getattr(asyncio, name)

    def get_running_loop(self) -> Self:
        return self

    def time(self) -> float:
        return self._now

    async def sleep(self, seconds: float) -> None:
        self._now += seconds
        await asyncio.sleep(0)


@pytest.fixture
def area() -> FakeArea:
    return FakeArea()


@pytest_asyncio.fixture
async def clip(area: FakeArea) -> AsyncIterator[ClipClient]:
    credentials = HueBridgeCredentials(
        hue_bridge_ip=BRIDGE_IP, hue_app_key=APP_KEY, hue_client_key=CLIENT_KEY
    )
    transport = httpx2.MockTransport(area.respond)
    async with ClipClient(credentials, transport=transport) as client:
        yield client


@pytest.fixture
def connection() -> FakeConnection:
    return FakeConnection()


@pytest.fixture
def dtls(connection: FakeConnection, monkeypatch: pytest.MonkeyPatch) -> FakeDtls:
    return FakeDtls(connection).install(monkeypatch)


def make_stream(clip: ClipClient, rate: int = MAX_RATE) -> EntertainmentStream:
    return EntertainmentStream(clip, AREA_ID, rate=rate)


def open_hue(area: FakeArea) -> Hue:
    transport = httpx2.MockTransport(area.respond)
    return Hue(BRIDGE_IP, APP_KEY, CLIENT_KEY, transport=transport)


class TestOpening:
    @pytest.mark.asyncio
    async def test_client_emits_retries_for_each_handshake_phase(
        self, area: FakeArea, impatient_handshake, monkeypatch
    ) -> None:
        bridge = FakeBridge(hellos_to_drop=1, finished_to_drop=1)
        async with bridge.listen() as port:
            monkeypatch.setattr(
                DtlsPskConnection,
                "connect",
                partial(DtlsPskConnection.connect, port=port),
            )
            rest = httpx2.MockTransport(area.respond)
            async with Hue("127.0.0.1", APP_KEY, CLIENT_KEY, transport=rest) as hue:
                tv = hue.entertainment.by_id(AREA_ID)
                async with (
                    asyncio.timeout(3),
                    hue.events.watch_retries() as retries,
                    tv.stream(),
                ):
                    seen = [await anext(retries), await anext(retries)]
                    assert not hue.events.running
                    assert seen == [
                        RetryEvent(
                            source="entertainment",
                            attempt=1,
                            max_retries=2,
                            delay_seconds=0.0,
                            phase=phase,
                            area_id=AREA_ID,
                        )
                        for phase in ("server_hello", "server_finished")
                    ]

    @pytest.mark.asyncio
    async def test_bridge_error_response_does_not_connect_or_stop(
        self, area: FakeArea, clip: ClipClient, dtls: FakeDtls
    ) -> None:
        area.rejections["start"] = ["area is busy"]
        stream = make_stream(clip)
        with pytest.raises(
            EntertainmentError, match="Could not start entertainment area: area is busy"
        ) as caught:
            await stream.open()
        assert isinstance(caught.value.__cause__, BridgeError)
        await stream.close()
        assert area.actions == ["start"]
        assert dtls.connection.connected_to is None
        assert not stream.sending
        with pytest.raises(EntertainmentError, match="not open"):
            _ = stream.frame

    @pytest.mark.asyncio
    async def test_a_missing_client_key_says_where_to_get_one(
        self, without_stored_credentials: None
    ) -> None:
        async with Hue(BRIDGE_IP, APP_KEY) as hue:
            with pytest.raises(MissingCredentialsError, match="HUE_CLIENT_KEY"):
                hue.entertainment.by_id(AREA_ID).stream()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("rate", [0, MAX_RATE + 1])
    async def test_an_impossible_rate_is_refused(
        self, clip: ClipClient, rate: int
    ) -> None:
        with pytest.raises(ValueError, match="frames per second"):
            make_stream(clip, rate=rate)

    @pytest.mark.asyncio
    async def test_starts_the_area_before_handshaking(
        self,
        area: FakeArea,
        clip: ClipClient,
        connection: FakeConnection,
        dtls: FakeDtls,
    ) -> None:
        async with make_stream(clip) as stream:
            assert area.actions == ["start"]
            assert stream.area.id == AREA_ID

        assert area.actions == ["start", "stop"]
        assert connection.connected_to == (BRIDGE_IP, APP_KEY, CLIENT_KEY)

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("rejections", "expected_notes", "actions"),
        [
            pytest.param([], [], ["start", "stop"], id="released-at-once"),
            pytest.param(
                [httpx2.ReadError("connection lost")],
                ["Could not release entertainment area: connection lost"],
                ["start", "stop", "stop"],
                id="released-on-close",
            ),
        ],
    )
    async def test_gives_the_area_back_when_the_handshake_fails(
        self,
        area: FakeArea,
        clip: ClipClient,
        monkeypatch: pytest.MonkeyPatch,
        rejections: list[str | httpx2.RequestError],
        expected_notes: list[str],
        actions: list[str],
    ) -> None:
        class Refusing:
            async def connect(self, *args: object, **kwargs: object) -> object:
                raise EntertainmentError("no answer")

        monkeypatch.setattr(dtls_module, "DtlsPskConnection", Refusing())
        area.rejections["stop"] = [*rejections]

        stream = make_stream(clip)
        with pytest.raises(EntertainmentError, match="no answer") as caught:
            await stream.open()

        assert area.actions == ["start", "stop"]
        with pytest.raises(EntertainmentError, match="not open"):
            _ = stream.area
        with pytest.raises(EntertainmentError, match="not open"):
            _ = stream.frame
        assert getattr(caught.value, "__notes__", []) == expected_notes
        await stream.close()
        assert area.actions == actions

    @pytest.mark.asyncio
    async def test_says_which_extra_is_missing(
        self,
        area: FakeArea,
        clip: ClipClient,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setitem(sys.modules, "hueify.entertainment.dtls", None)

        with pytest.raises(MissingDependencyError, match=r"hueify\[entertainment\]"):
            await make_stream(clip).open()

        assert area.actions == []

    @pytest.mark.asyncio
    async def test_opening_twice_keeps_the_one_session(
        self, area: FakeArea, clip: ClipClient, dtls: FakeDtls
    ) -> None:
        stream = make_stream(clip)
        async with stream:
            await stream.open()
            assert area.actions == ["start"]

    def test_the_frame_is_not_there_before_the_stream_is_open(
        self, clip: ClipClient
    ) -> None:
        stream = make_stream(clip)

        with pytest.raises(EntertainmentError, match="not open"):
            stream.set_all("red")
        with pytest.raises(EntertainmentError, match="not open"):
            _ = stream.channels


class TestUnansweredStart:
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("streamer", "actions"),
        [(OUR_ID, ["start", "stop"]), (OTHER_ID, ["start"])],
        ids=["ours", "taken-over"],
    )
    async def test_releases_the_area_only_if_it_is_ours(
        self,
        area: FakeArea,
        clip: ClipClient,
        dtls: FakeDtls,
        streamer: UUID,
        actions: list[str],
    ) -> None:
        area.lose_start_reply = True
        area.streamer = streamer
        stream = make_stream(clip)

        with pytest.raises(BridgeConnectionError, match="reply lost") as caught:
            await stream.open()
        await stream.close()

        assert not hasattr(caught.value, "__notes__")
        assert area.actions == actions
        assert dtls.connection.connected_to is None
        assert not stream.sending

    @pytest.mark.asyncio
    async def test_says_when_nobody_knows_who_is_streaming(
        self, area: FakeArea, clip: ClipClient, dtls: FakeDtls
    ) -> None:
        area.lose_start_reply = True
        stream = make_stream(clip)

        with pytest.raises(BridgeConnectionError, match="reply lost") as caught:
            await stream.open()
        assert "does not say which application" in caught.value.__notes__[0]
        with pytest.raises(EntertainmentError, match="does not say which application"):
            await stream.close()
        assert area.actions == ["start"]

        area.status = "inactive"
        await stream.close()
        assert area.actions == ["start"]

    @pytest.mark.asyncio
    async def test_a_cancelled_start_gives_the_area_back(
        self, area: FakeArea, dtls: FakeDtls
    ) -> None:
        started = asyncio.Event()
        area.streamer = OUR_ID

        async def respond(request: httpx2.Request) -> httpx2.Response:
            reply = area.respond(request)
            if area.actions == ["start"] and request.method == "PUT":
                started.set()
                await asyncio.Event().wait()
            return reply

        transport = httpx2.MockTransport(respond)
        async with (
            asyncio.timeout(1),
            Hue(BRIDGE_IP, APP_KEY, CLIENT_KEY, transport=transport) as hue,
        ):
            stream = hue.entertainment.by_id(AREA_ID).stream()
            opening = asyncio.create_task(stream.open())
            await started.wait()
            opening.cancel()
            with pytest.raises(asyncio.CancelledError):
                await opening
            assert area.actions == ["start", "stop"]
            assert not stream.sending


class TestClosingTheClient:
    @pytest.mark.asyncio
    async def test_open_streams_are_closed_and_released_once(
        self, area: FakeArea, connection: FakeConnection, dtls: FakeDtls
    ) -> None:
        hue = open_hue(area)
        stream = hue.entertainment.by_id(AREA_ID).stream()
        prepared = hue.entertainment.by_id(AREA_ID).stream()
        async with asyncio.timeout(1):
            await stream.open()
            await connection.next_frame()

            await asyncio.gather(hue.close(), stream.close())
            await hue.close()
            await prepared.close()

            assert not stream.sending
            assert connection.closed
            assert area.actions == ["start", "stop"]
            with pytest.raises(RuntimeError, match="after the client has closed"):
                await stream.open()

    @pytest.mark.asyncio
    async def test_a_stream_that_is_still_opening_does_not_outlive_the_client(
        self,
        area: FakeArea,
        connection: FakeConnection,
        dtls: FakeDtls,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        entered, release = asyncio.Event(), asyncio.Event()

        async def connect(*args: object, **kwargs: object) -> FakeConnection:
            entered.set()
            await release.wait()
            return connection

        monkeypatch.setattr(dtls, "connect", connect)
        hue = open_hue(area)
        stream = hue.entertainment.by_id(AREA_ID).stream()
        async with asyncio.timeout(1), asyncio.TaskGroup() as tasks:
            tasks.create_task(stream.open())
            await entered.wait()
            tasks.create_task(hue.close())
            await asyncio.sleep(0)
            release.set()

        assert not stream.sending
        assert connection.closed
        assert area.actions == ["start", "stop"]

    @pytest.mark.asyncio
    async def test_a_failed_release_is_raised_after_everything_else_is_closed(
        self, area: FakeArea, connection: FakeConnection, dtls: FakeDtls
    ) -> None:
        area.rejections["stop"] = ["stop rejected"]
        hue = open_hue(area)
        stream = hue.entertainment.by_id(AREA_ID).stream()
        async with asyncio.timeout(1):
            await stream.open()
            with pytest.raises(BridgeError, match="stop rejected"):
                await hue.close()
            assert connection.closed
            with pytest.raises(RuntimeError, match="closed"):
                await hue.lights.list()
            await hue.close()


class TestSending:
    @pytest.mark.asyncio
    async def test_sends_frames_of_the_area_on_its_own(
        self,
        clip: ClipClient,
        connection: FakeConnection,
        dtls: FakeDtls,
    ) -> None:
        async with make_stream(clip) as stream:
            stream.set_all("red")
            for _ in range(2):
                await connection.next_frame()

        assert {len(frame) for frame in connection.sent} == {frame_length(2)}
        assert stream.stats.frames_sent == len(connection.sent)

    @pytest.mark.asyncio
    async def test_the_first_frame_carries_the_colors_set_after_opening(
        self,
        clip: ClipClient,
        connection: FakeConnection,
        dtls: FakeDtls,
    ) -> None:
        async with make_stream(clip) as stream:
            stream.set_all("red")
            await connection.next_frame()

        assert connection.sent[0][CHANNELS_AT:] == (
            b"\x00\xff\xff\x00\x00\x00\x00\x01\xff\xff\x00\x00\x00\x00"
        )

    @pytest.mark.asyncio
    async def test_keeps_resending_the_last_frame_so_the_area_stays_alive(
        self,
        clip: ClipClient,
        connection: FakeConnection,
        dtls: FakeDtls,
    ) -> None:
        async with make_stream(clip) as stream:
            stream.set_all("red")
            for _ in range(3):
                await connection.next_frame()

        colors = {frame[CHANNELS_AT:] for frame in connection.sent}
        sequences = [frame[SEQUENCE_BYTE] for frame in connection.sent]

        assert len(colors) == 1
        assert sequences == sorted(sequences)
        assert len(set(sequences)) == len(sequences)

    @pytest.mark.asyncio
    async def test_a_write_is_never_split_across_two_frames(
        self,
        clip: ClipClient,
        connection: FakeConnection,
        dtls: FakeDtls,
    ) -> None:
        async with make_stream(clip) as stream:
            for color in ("red", "blue", "red"):
                stream.set(0, color)
                stream.set(1, color)
                await connection.next_frame()

        assert len({frame[CHANNELS_AT:] for frame in connection.sent}) == 2
        for frame in connection.sent:
            first, second = frame[CHANNELS_AT:][1:7], frame[CHANNELS_AT:][8:14]
            assert first == second


class TestSources:
    @pytest.mark.asyncio
    async def test_a_source_paints_every_frame_at_the_rate_of_the_stream(
        self,
        clip: ClipClient,
        connection: FakeConnection,
        dtls: FakeDtls,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(stream_module, "asyncio", VirtualTimeAsyncio())
        ticks: list[Tick] = []

        def render(frame: object, tick: Tick) -> None:
            ticks.append(tick)

        async with make_stream(clip, rate=50) as stream:
            running = asyncio.create_task(stream.run(render))
            for _ in range(3):
                await connection.next_frame()
            running.cancel()

        assert len(ticks) == len(connection.sent) >= 3
        assert [tick.index for tick in ticks] == list(range(len(ticks)))
        assert [tick.elapsed for tick in ticks] == pytest.approx(
            [0.02 * frame for frame in range(1, len(ticks) + 1)]
        )
        assert [tick.delta for tick in ticks] == pytest.approx([0.02] * len(ticks))

    @pytest.mark.asyncio
    async def test_an_object_with_a_render_method_is_a_source_too(
        self,
        clip: ClipClient,
        connection: FakeConnection,
        dtls: FakeDtls,
    ) -> None:
        class Pulse:
            def render(self, frame, tick: Tick) -> None:
                frame.set_all("white", brightness_fraction=0.5)

        async with make_stream(clip) as stream:
            running = asyncio.create_task(stream.run(Pulse()))
            frame = await connection.next_frame()
            running.cancel()

        assert frame[CHANNELS_AT:][1:3] == b"\x80\x00"

    @pytest.mark.asyncio
    async def test_a_source_that_raises_stops_the_stream_and_says_why(
        self,
        clip: ClipClient,
        dtls: FakeDtls,
    ) -> None:
        def broken(frame: object, tick: Tick) -> None:
            raise ZeroDivisionError("bad envelope")

        async with make_stream(clip) as stream:
            with pytest.raises(ZeroDivisionError, match="bad envelope"):
                await stream.run(broken)

            assert not stream.sending
            assert isinstance(stream.error, ZeroDivisionError)

    @pytest.mark.asyncio
    async def test_a_second_source_is_refused_until_the_first_one_ends(
        self, clip: ClipClient, connection: FakeConnection, dtls: FakeDtls
    ) -> None:
        painted: list[str] = []

        async with asyncio.timeout(2), make_stream(clip) as stream:
            first = asyncio.create_task(
                stream.run(lambda frame, tick: painted.append("first"))
            )
            await connection.next_frame()
            with pytest.raises(EntertainmentError, match="already painting"):
                await stream.run(lambda frame, tick: painted.append("refused"))
            await connection.next_frame()
            first.cancel()
            with pytest.raises(asyncio.CancelledError):
                await first
            assert set(painted) == {"first"}

            second = asyncio.create_task(
                stream.run(lambda frame, tick: painted.append("second"))
            )
            await connection.next_frame()
            assert painted[-1] == "second"
            await stream.close()
            await second

    @pytest.mark.asyncio
    async def test_a_reopened_stream_takes_a_new_source(
        self, clip: ClipClient, connection: FakeConnection, dtls: FakeDtls
    ) -> None:
        painted: list[str] = []
        stream = make_stream(clip)

        async with asyncio.timeout(2), stream:
            before = asyncio.create_task(stream.run(lambda frame, tick: None))
            await connection.next_frame()
            await stream.close()
            await stream.open()
            after = asyncio.create_task(
                stream.run(lambda frame, tick: painted.append("after"))
            )
            await before
            for _ in range(2):
                await connection.next_frame()
            assert len(painted) >= 2
            await stream.close()
            await after

    @pytest.mark.asyncio
    async def test_a_source_needs_an_open_stream(
        self, clip: ClipClient, dtls: FakeDtls
    ) -> None:
        with pytest.raises(EntertainmentError, match="not open"):
            await make_stream(clip).run(lambda frame, tick: None)

    @pytest.mark.asyncio
    async def test_an_async_source_is_refused(
        self, clip: ClipClient, dtls: FakeDtls
    ) -> None:
        async def render(frame: object, tick: Tick) -> None:
            raise AssertionError("never awaited")

        class AsyncSource:
            async def render(self, frame: object, tick: Tick) -> None:
                raise AssertionError("never awaited")

        async with make_stream(clip) as stream:
            with pytest.raises(TypeError, match="must not be async"):
                await stream.run(render)
            with pytest.raises(TypeError, match="must not be async"):
                await stream.run(AsyncSource())
            assert stream.sending


class TestFailures:
    @pytest.mark.asyncio
    async def test_a_dead_sender_accepts_no_more_colors(
        self, clip: ClipClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        failure = EntertainmentError("peer closed the session")
        FakeDtls(FakeConnection(fail_on_send=failure)).install(monkeypatch)
        stream = make_stream(clip)

        async with asyncio.timeout(1), stream:
            stream.set_all("red")
            with pytest.raises(EntertainmentError, match="peer closed"):
                await stream.wait_closed()

            with pytest.raises(EntertainmentError, match="stopped sending") as caught:
                stream.set_all("blue")
            assert caught.value.__cause__ is failure
            with pytest.raises(EntertainmentError, match="stopped sending"):
                stream.set(0, "blue")
            with pytest.raises(EntertainmentError) as rerun:
                await stream.run(lambda frame, tick: None)
            assert rerun.value is failure

        assert stream.error is failure
        replacement = FakeConnection()
        FakeDtls(replacement).install(monkeypatch)
        async with stream:
            stream.set_all("blue")
            await replacement.next_frame()

    @pytest.mark.asyncio
    async def test_wait_closed_preserves_the_failure_after_cleanup(
        self, clip, monkeypatch
    ):
        error = EntertainmentError("stream gone")
        failed = FakeConnection(fail_on_send=error)
        FakeDtls(failed).install(monkeypatch)
        stream = make_stream(clip)
        async with stream:
            async with asyncio.timeout(1):
                while stream.sending:
                    await asyncio.sleep(0)

        for _ in range(2):
            with pytest.raises(EntertainmentError) as caught:
                await stream.wait_closed()
            assert caught.value is error
        assert stream.error is error
        assert failed.closed

    @pytest.mark.asyncio
    async def test_reopening_after_failure_releases_old_connection_and_resets_session(
        self, area, clip, monkeypatch
    ):
        failed = FakeConnection(fail_on_send=EntertainmentError("stream gone"))
        FakeDtls(failed).install(monkeypatch)
        stream = make_stream(clip)
        await stream.open()
        with pytest.raises(EntertainmentError, match="stream gone"):
            await stream.wait_closed()
        previous_start = stream.stats.started_at
        replacement = FakeConnection()
        FakeDtls(replacement).install(monkeypatch)
        async with stream:
            assert failed.closed
            assert area.actions == ["start", "stop", "start"]
            assert stream.sending
            assert stream.error is None
            assert stream.stats.frames_sent == 0
            assert stream.stats.late_frames == 0
            assert stream.stats.started_at > previous_start
        assert replacement.closed
        assert area.actions == ["start", "stop"] * 2

    @pytest.mark.asyncio
    async def test_successful_sessions_reset_frame_counts_when_reopened(
        self, clip, monkeypatch
    ):
        first = FakeConnection()
        FakeDtls(first).install(monkeypatch)
        stream = make_stream(clip)
        async with stream:
            await first.next_frame()
        assert stream.stats.frames_sent > 0
        second = FakeConnection()
        FakeDtls(second).install(monkeypatch)
        async with stream:
            assert stream.stats.frames_sent == 0

    @pytest.mark.asyncio
    async def test_concurrent_open_calls_share_one_connection(
        self, area, clip, dtls, connection, monkeypatch
    ):
        entered, release = asyncio.Event(), asyncio.Event()

        async def connect(*args, **kwargs):
            entered.set()
            await release.wait()
            return connection

        connector = AsyncMock(side_effect=connect)
        monkeypatch.setattr(dtls, "connect", connector)
        stream = make_stream(clip)
        async with AsyncExitStack() as cleanup:
            cleanup.push_async_callback(stream.close)
            async with asyncio.timeout(1), asyncio.TaskGroup() as tasks:
                first = tasks.create_task(stream.open())
                await entered.wait()
                second = tasks.create_task(stream.open())
                release.set()
                assert await first is stream
                assert await second is stream
            connector.assert_awaited_once()
            assert area.actions == ["start"]
        assert connection.closed

    @pytest.mark.asyncio
    async def test_a_broken_connection_surfaces_where_it_is_awaited(
        self,
        clip: ClipClient,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        failing = FakeConnection(fail_on_send=EntertainmentError("stream gone"))
        FakeDtls(failing).install(monkeypatch)

        async with make_stream(clip) as stream:
            with pytest.raises(EntertainmentError, match="stream gone") as caught:
                await stream.wait_closed()

            assert caught.value is stream.error

        with pytest.raises(EntertainmentError) as after_close:
            await stream.wait_closed()
        assert after_close.value is caught.value
        assert failing.closed

    @pytest.mark.asyncio
    async def test_cancelling_one_waiter_does_not_stop_the_shared_stream(
        self,
        clip: ClipClient,
        dtls: FakeDtls,
    ) -> None:
        async with make_stream(clip) as stream:
            waiting = asyncio.create_task(stream.wait_closed())
            await asyncio.sleep(0)
            waiting.cancel()

            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(waiting, timeout=1)
            assert stream.sending

    @pytest.mark.asyncio
    async def test_closing_gives_the_area_back_and_closes_the_socket(
        self,
        area: FakeArea,
        clip: ClipClient,
        connection: FakeConnection,
        dtls: FakeDtls,
    ) -> None:
        stream = make_stream(clip)
        await stream.open()

        await stream.close()

        assert not stream.sending
        assert connection.closed
        assert area.actions == ["start", "stop"]

    @pytest.mark.asyncio
    async def test_closing_twice_releases_the_area_only_once(
        self,
        area: FakeArea,
        clip: ClipClient,
        dtls: FakeDtls,
    ) -> None:
        stream = make_stream(clip)
        await stream.open()

        await stream.close()
        await stream.close()

        assert area.actions == ["start", "stop"]
        with pytest.raises(EntertainmentError, match="not open"):
            _ = stream.area

    @pytest.mark.asyncio
    @pytest.mark.parametrize("status", ["active", None])
    async def test_rejected_release_raises_and_can_be_retried(
        self,
        area: FakeArea,
        clip: ClipClient,
        dtls: FakeDtls,
        status: str | None,
    ) -> None:
        area.rejections["stop"] = ["stop rejected"]
        stream = make_stream(clip)
        await stream.open()
        area.status = status

        with pytest.raises(BridgeError, match="stop rejected"):
            await stream.close()

        assert area.reads == 2
        await stream.close()
        await stream.close()
        assert area.actions == ["start", "stop", "stop"]

    @pytest.mark.asyncio
    async def test_an_unreadable_area_does_not_hide_the_rejected_release(
        self, area: FakeArea, clip: ClipClient, dtls: FakeDtls
    ) -> None:
        area.rejections["stop"] = ["stop rejected"]
        stream = make_stream(clip)
        await stream.open()
        area.status = {"not": "a status"}

        with pytest.raises(BridgeError, match="stop rejected"):
            await stream.close()

        assert area.reads == 2

    @pytest.mark.asyncio
    async def test_a_failing_source_is_logged_with_its_traceback_and_still_closes(
        self,
        area: FakeArea,
        clip: ClipClient,
        connection: FakeConnection,
        dtls: FakeDtls,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        failure = LookupError("no color left")

        def render(frame: Frame, tick: Tick) -> None:
            raise failure

        async with asyncio.timeout(1), make_stream(clip) as stream:
            with pytest.raises(LookupError) as caught:
                await stream.run(render)

        assert caught.value is failure
        assert connection.closed
        assert area.actions == ["start", "stop"]
        assert [record.exc_info[1] for record in caplog.records] == [failure]

    @pytest.mark.asyncio
    async def test_transport_failure_closes_locally_and_can_retry_release(
        self,
        area: FakeArea,
        clip: ClipClient,
        connection: FakeConnection,
        dtls: FakeDtls,
    ) -> None:
        error = httpx2.ReadError("connection lost")
        area.rejections["stop"] = [error]
        stream = make_stream(clip)
        await stream.open()

        with pytest.raises(BridgeConnectionError, match="connection lost") as caught:
            await stream.close()

        assert caught.value.__cause__ is error
        assert not stream.sending
        assert connection.closed
        with pytest.raises(EntertainmentError, match="not open"):
            _ = stream.frame
        with pytest.raises(EntertainmentError, match="not open"):
            _ = stream.area
        await stream.close()
        assert area.actions == ["start", "stop", "stop"]

    @pytest.mark.asyncio
    async def test_an_area_the_bridge_already_took_away_still_closes(
        self,
        area: FakeArea,
        clip: ClipClient,
        connection: FakeConnection,
        dtls: FakeDtls,
    ) -> None:
        area.rejections["stop"] = ["not streaming"]

        async with make_stream(clip) as stream:
            area.status = "inactive"

        assert connection.closed
        assert area.reads == 2
        await stream.close()
        assert area.actions == ["start", "stop"]

    @pytest.mark.asyncio
    async def test_waiting_on_a_stream_that_was_never_opened_returns(
        self, area: FakeArea, clip: ClipClient
    ) -> None:
        stream = make_stream(clip)
        await asyncio.wait_for(stream.wait_closed(), timeout=1)
        assert not stream.sending
        assert stream.error is None
        assert area.actions == []


class TestAreaState:
    @pytest.mark.asyncio
    async def test_the_sender_and_the_snapshot_do_not_follow_the_bridge(
        self,
        area: FakeArea,
        clip: ClipClient,
        connection: FakeConnection,
        dtls: FakeDtls,
    ) -> None:
        async with make_stream(clip) as stream:
            assert area.status == "active"
            assert not stream.area.is_streaming
            area.status = "inactive"
            await connection.next_frame()
            assert stream.sending
            assert stream.error is None


class TestGeometry:
    @pytest.mark.asyncio
    async def test_channels_come_with_the_positions_of_the_area(
        self,
        clip: ClipClient,
        dtls: FakeDtls,
    ) -> None:
        async with make_stream(clip) as stream:
            channels = stream.channels

        assert [channel.channel_id for channel in channels] == [0, 1]
        assert channels[0].position.x == -1.0
        assert channels[1].position.z == 0.5
