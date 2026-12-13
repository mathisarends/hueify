import asyncio
import contextlib
import json
from collections.abc import AsyncIterator, Iterator, Sequence
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch
from uuid import UUID

import httpx2
import pytest

from hueify import ReconnectPolicy, StreamAuthenticationError
from hueify.clip.events.bus import EventBus
from hueify.clip.events.connection import StreamConnection
from hueify.clip.events.sse import ServerSentEventStream
from hueify.clip.models import (
    BehaviorInstanceEvent,
    GroupedLightEvent,
    HueEvent,
    LightEvent,
    MotionEvent,
    SmartSceneEvent,
)
from hueify.credentials import HueBridgeCredentials

URL = "https://192.168.1.1/eventstream/clip/v2"


def make_credentials() -> HueBridgeCredentials:
    return HueBridgeCredentials(
        hue_bridge_ip="192.168.1.1",
        hue_app_key="a" * 20,
    )


def make_stream() -> tuple[ServerSentEventStream, AsyncMock, StreamConnection]:
    bus = AsyncMock(spec=EventBus)
    connection = StreamConnection()
    stream = ServerSentEventStream(
        credentials=make_credentials(),
        event_bus=bus,
        connection=connection,
        policy=ReconnectPolicy(),
    )
    return stream, bus, connection


def make_raw_event(resource_type: str = "light", *, number: int = 1) -> dict:
    return {
        "id": str(UUID(int=number)),
        "type": resource_type,
        "owner": {
            "rid": str(UUID(int=100 + number)),
            "rtype": "device",
        },
    }


def make_sse(data: object, event_id: str = "") -> httpx2.ServerSentEvent:
    return httpx2.ServerSentEvent(data=json.dumps(data), id=event_id)


def _wire_format(sse: httpx2.ServerSentEvent) -> bytes:
    lines = [f"id: {sse.id}"] if sse.id else []
    lines.append(f"data: {sse.data}")
    return ("\n".join(lines) + "\n\n").encode()


@contextlib.contextmanager
def patched_bridge(
    events: Sequence[httpx2.ServerSentEvent] = (),
    status_code: int = 200,
    content_type: str = "text/event-stream",
    connect_error: Exception | None = None,
    stream_error: Exception | None = None,
) -> Iterator[list[httpx2.Request]]:
    """Replace the bridge with a canned response and capture outgoing requests."""
    sent: list[httpx2.Request] = []

    async def body() -> AsyncIterator[bytes]:
        # A comment line carries no event; servers use them as a greeting.
        yield b": hi\n\n"
        for sse in events:
            yield _wire_format(sse)
        if stream_error is not None:
            raise stream_error

    def respond(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        if connect_error is not None:
            raise connect_error
        return httpx2.Response(
            status_code, headers={"Content-Type": content_type}, content=body()
        )

    real_client = httpx2.AsyncClient

    def bridge_client(**kwargs: object) -> httpx2.AsyncClient:
        return real_client(**{**kwargs, "transport": httpx2.MockTransport(respond)})

    with patch.object(httpx2, "AsyncClient", side_effect=bridge_client):
        yield sent


class TestHandleSse:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("operation", ["add", "update", "delete", "future_action"])
    @pytest.mark.parametrize(
        "kind, event_model",
        [
            ("light", LightEvent),
            ("grouped_light", GroupedLightEvent),
            ("motion", MotionEvent),
            ("smart_scene", SmartSceneEvent),
        ],
    )
    async def test_resource_events_retain_container_operation_and_time(
        self, operation: str, kind: str, event_model: type[HueEvent]
    ) -> None:
        stream, bus, _ = make_stream()
        raw = make_raw_event(kind)
        await stream._handle_sse(
            make_sse(
                [
                    {
                        "type": operation,
                        "creationtime": "2026-10-31T12:00:00Z",
                        "data": [raw, {"type": "light"}],
                    },
                    {"type": "update", "data": [make_raw_event("future_sensor")]},
                ]
            )
        )
        changed, future = (call.args[0] for call in bus.dispatch.await_args_list)
        assert isinstance(changed, event_model)
        assert changed.type == kind
        assert changed.operation == operation
        assert changed.creationtime == datetime(2026, 10, 31, 12, tzinfo=UTC)
        assert str(changed.id) == raw["id"]
        assert future.operation == "update"
        assert future.creationtime is None

    @pytest.mark.asyncio
    async def test_partial_behavior_instance_event_accepts_nested_dependee(
        self,
    ) -> None:
        stream, bus, _ = make_stream()
        rid = UUID(int=2)
        event = {
            "type": "behavior_instance",
            "id": str(UUID(int=1)),
            "dependees": [
                {"level": "critical", "target": {"rid": str(rid), "rtype": "device"}}
            ],
        }

        await stream._handle_sse(make_sse([{"type": "update", "data": [event]}]))

        bus.dispatch.assert_awaited_once()
        dispatched = bus.dispatch.await_args.args[0]
        assert isinstance(dispatched, BehaviorInstanceEvent)
        (dependee,) = dispatched.dependees
        assert dependee.rid == rid
        assert dependee.rtype == "device"
        assert dependee.level == "critical"
        assert dispatched.enabled is None

    @pytest.mark.asyncio
    async def test_future_types_and_invalid_events_do_not_hide_valid_siblings(
        self,
    ) -> None:
        stream, bus, _ = make_stream()
        first = make_raw_event()
        future = {**make_raw_event("future_sensor", number=2), "new_field": 42}
        last = make_raw_event(number=3)
        await stream._handle_sse(
            make_sse(
                [
                    {"data": [first, future, {"type": "light"}, last]},
                    {"data": "invalid container"},
                    42,
                    {"data": [make_raw_event(number=4)]},
                ]
            )
        )
        events = [call.args[0] for call in bus.dispatch.await_args_list]
        assert [event.id.int for event in events] == [1, 2, 3, 4]
        assert isinstance(events[0], LightEvent)
        assert type(events[1]) is HueEvent
        assert events[1].type == "future_sensor"
        assert events[1].model_extra == {"owner": future["owner"], "new_field": 42}
        assert str(events[2].id) == last["id"]

    @pytest.mark.asyncio
    async def test_dispatches_event_from_valid_payload(self) -> None:
        stream, bus, _ = make_stream()
        event = make_raw_event()
        event["unknown_future_field"] = {"nested": [1, 2, 3]}
        sse = make_sse([{"data": [event]}])

        await stream._handle_sse(sse)

        dispatched = bus.dispatch.await_args.args[0]
        assert isinstance(dispatched, LightEvent)
        assert dispatched.model_extra == {"unknown_future_field": {"nested": [1, 2, 3]}}

    @pytest.mark.asyncio
    async def test_request_fragments_in_events_keep_firmware_extensions(self) -> None:
        stream, bus, _ = make_stream()
        event = make_raw_event()
        event["metadata"] = {"name": "Desk", "future_metadata": {"kept": True}}

        await stream._handle_sse(make_sse([{"data": [event]}]))

        dispatched = bus.dispatch.await_args.args[0]
        assert dispatched.metadata.model_dump(exclude_none=True) == event["metadata"]

    @pytest.mark.asyncio
    async def test_dispatches_multiple_events_from_single_payload(self) -> None:
        stream, bus, _ = make_stream()
        sse = make_sse([{"data": [make_raw_event(), make_raw_event(number=2)]}])

        await stream._handle_sse(sse)

        assert [call.args[0].id.int for call in bus.dispatch.await_args_list] == [1, 2]

    @pytest.mark.asyncio
    async def test_dispatches_events_from_multiple_containers(self) -> None:
        stream, bus, _ = make_stream()
        sse = make_sse(
            [{"data": [make_raw_event()]}, {"data": [make_raw_event(number=2)]}]
        )

        await stream._handle_sse(sse)

        assert [call.args[0].id.int for call in bus.dispatch.await_args_list] == [1, 2]

    @pytest.mark.asyncio
    async def test_skips_container_without_data_key(self) -> None:
        stream, bus, _ = make_stream()
        sse = make_sse([{"other": "field"}])

        await stream._handle_sse(sse)

        assert not bus.dispatch.called

    @pytest.mark.asyncio
    async def test_dispatches_unmodelled_resource_type_as_a_plain_event(self) -> None:
        stream, bus, _ = make_stream()
        sse = make_sse([{"data": [make_raw_event("future_sensor")]}])

        await stream._handle_sse(sse)

        dispatched = bus.dispatch.await_args.args[0]
        assert type(dispatched) is HueEvent
        assert dispatched.type == "future_sensor"

    @pytest.mark.asyncio
    async def test_drops_a_payload_that_does_not_match_the_event_schema(self) -> None:
        stream, bus, _ = make_stream()
        sse = make_sse([{"data": [{"type": "light"}]}])  # no id

        await stream._handle_sse(sse)

        assert not bus.dispatch.called

    @pytest.mark.asyncio
    async def test_does_not_raise_on_invalid_json(self) -> None:
        stream, bus, _ = make_stream()
        sse = httpx2.ServerSentEvent(data="not valid json {")

        await stream._handle_sse(sse)

        assert not bus.dispatch.called

    @pytest.mark.asyncio
    async def test_dispatch_failure_does_not_hide_later_events(self) -> None:
        stream, bus, _ = make_stream()
        bus.dispatch.side_effect = [RuntimeError("dispatch failed"), None]
        sse = make_sse([{"data": [make_raw_event(), make_raw_event(number=2)]}])

        await stream._handle_sse(sse)

        assert [call.args[0].id.int for call in bus.dispatch.await_args_list] == [1, 2]


class TestRunOnce:
    @pytest.mark.asyncio
    async def test_applies_distinct_connection_and_read_timeouts_in_seconds(
        self,
    ) -> None:
        stream = ServerSentEventStream(
            credentials=make_credentials(),
            event_bus=EventBus(),
            connection=StreamConnection(),
            policy=ReconnectPolicy(
                connect_timeout_seconds=1.5, read_timeout_seconds=42
            ),
        )

        with patched_bridge() as sent:
            await stream.run_once()

        assert sent[0].extensions["timeout"] == {
            "connect": 1.5,
            "read": 42,
            "write": 1.5,
            "pool": 1.5,
        }

    @pytest.mark.asyncio
    async def test_dispatches_received_events(self) -> None:
        stream, bus, _ = make_stream()

        with patched_bridge([make_sse([{"data": [make_raw_event()]}])]):
            await stream.run_once()

        bus.dispatch.assert_awaited_once()
        assert bus.dispatch.await_args.args[0].id == UUID(int=1)

    @pytest.mark.asyncio
    async def test_marks_the_connection_open_while_consuming(self) -> None:
        stream, _, connection = make_stream()
        seen: list[bool] = []
        connection.on_change(lambda status: _record(seen, status.connected))

        with patched_bridge([make_sse([{"data": [make_raw_event()]}])]):
            await stream.run_once()

        assert seen == [True]
        assert connection.last_event_at is not None

    @pytest.mark.asyncio
    async def test_returns_when_the_bridge_ends_the_stream(self) -> None:
        stream, bus, connection = make_stream()

        with patched_bridge():
            await asyncio.wait_for(stream.run_once(), timeout=1)

        assert connection.last_event_at is None
        assert not bus.dispatch.called

    @pytest.mark.asyncio
    async def test_raises_on_connection_error(self) -> None:
        stream, _, _ = make_stream()

        with (
            patched_bridge(connect_error=httpx2.ConnectError("refused")),
            pytest.raises(httpx2.ConnectError),
        ):
            await stream.run_once()

    @pytest.mark.asyncio
    async def test_raises_authentication_error_on_rejected_key(self) -> None:
        stream, _, _ = make_stream()

        with patched_bridge(status_code=401), pytest.raises(StreamAuthenticationError):
            await stream.run_once()

    @pytest.mark.asyncio
    async def test_raises_status_error_on_server_failure(self) -> None:
        stream, _, _ = make_stream()

        with patched_bridge(status_code=503), pytest.raises(httpx2.HTTPStatusError):
            await stream.run_once()

    @pytest.mark.asyncio
    async def test_rejects_a_non_event_stream_before_marking_connected(self) -> None:
        stream, _, connection = make_stream()
        seen: list[bool] = []
        connection.on_change(lambda status: _record(seen, status.connected))

        with patched_bridge(content_type="text/html"), pytest.raises(httpx2.SSEError):
            await stream.run_once()

        assert seen == []
        assert connection.connected is False

    @pytest.mark.asyncio
    async def test_first_connection_sends_no_resume_header(self) -> None:
        stream, _, _ = make_stream()

        with patched_bridge() as sent:
            await stream.run_once()

        assert "Last-Event-ID" not in sent[-1].headers

    @pytest.mark.asyncio
    async def test_reconnect_resumes_after_the_last_seen_event(self) -> None:
        stream, _, _ = make_stream()
        sse = make_sse([{"data": [make_raw_event()]}], event_id="42")

        with patched_bridge([sse]):
            await stream.run_once()

        with patched_bridge() as sent:
            await stream.run_once()

        assert sent[-1].headers["Last-Event-ID"] == "42"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("event_id", ["42\u00e4", "42 ", "4\x012"])
    async def test_an_id_that_fits_in_no_header_starts_a_fresh_subscription(
        self, event_id: str
    ) -> None:
        stream, _, _ = make_stream()
        unusable = make_sse([{"data": [make_raw_event()]}], event_id=event_id)
        usable = make_sse([{"data": [make_raw_event()]}], event_id="84")

        with patched_bridge([make_sse([], event_id="42"), unusable]):
            await stream.run_once()
        with patched_bridge([usable]) as fresh:
            await stream.run_once()
        with patched_bridge() as resumed:
            await stream.run_once()

        assert "Last-Event-ID" not in fresh[-1].headers
        assert resumed[-1].headers["Last-Event-ID"] == "84"

    @pytest.mark.asyncio
    async def test_discards_resume_id_after_attempt_fails_without_an_event(
        self,
    ) -> None:
        stream, _, _ = make_stream()
        sse = make_sse([{"data": [make_raw_event()]}], event_id="42")

        with patched_bridge([sse]):
            await stream.run_once()

        with patched_bridge(status_code=400), pytest.raises(httpx2.HTTPStatusError):
            await stream.run_once()

        with patched_bridge() as sent:
            await stream.run_once()

        assert "Last-Event-ID" not in sent[-1].headers

    @pytest.mark.asyncio
    @pytest.mark.parametrize("failure", ["connect", "read", "server"])
    async def test_transport_and_server_failures_preserve_the_resume_id(self, failure):
        stream, _, _ = make_stream()
        with patched_bridge([make_sse([{"data": [make_raw_event()]}], event_id="42")]):
            await stream.run_once()

        failures = {
            "connect": {"connect_error": httpx2.ConnectError("offline")},
            "read": {"stream_error": httpx2.ReadTimeout("silent")},
            "server": {"status_code": 503},
        }
        with patched_bridge(**failures[failure]), pytest.raises(httpx2.HTTPError):
            await stream.run_once()
        with patched_bridge() as sent:
            await stream.run_once()
        assert sent[-1].headers["Last-Event-ID"] == "42"

    @pytest.mark.asyncio
    async def test_keeps_new_resume_id_after_attempt_fails_following_an_event(
        self,
    ) -> None:
        stream, _, _ = make_stream()
        old_sse = make_sse([{"data": [make_raw_event()]}], event_id="42")
        new_sse = make_sse([{"data": [make_raw_event()]}], event_id="84")

        with patched_bridge([old_sse]):
            await stream.run_once()

        with (
            patched_bridge([new_sse], stream_error=httpx2.ReadError("reset")),
            pytest.raises(httpx2.ReadError),
        ):
            await stream.run_once()

        with patched_bridge() as sent:
            await stream.run_once()

        assert sent[-1].headers["Last-Event-ID"] == "84"


async def _record(seen: list[bool], connected: bool) -> None:
    seen.append(connected)
