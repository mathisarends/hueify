import asyncio
import random
from unittest.mock import AsyncMock, patch

import httpx2
import pytest

from hueify import ReconnectPolicy, RetryEvent
from hueify.clip import EventStream
from hueify.credentials import HueBridgeCredentials


def make_events(limit: int) -> EventStream:
    credentials = HueBridgeCredentials(HUE_BRIDGE_IP="192.0.2.1", HUE_APP_KEY="a" * 40)
    policy = ReconnectPolicy(
        initial_backoff=0.001, max_backoff=0.001, max_retries=limit
    )
    return EventStream(credentials, policy)


@pytest.mark.parametrize(
    ("event", "text"),
    [
        (
            RetryEvent(source="sse", attempt=1, max_retries=3, delay_seconds=4.2),
            "SSE: retrying 1/3 in 4.2s",
        ),
        (
            RetryEvent(source="sse", attempt=4, max_retries=None, delay_seconds=12.34),
            "SSE: retrying 4 in 12.3s",
        ),
        (
            RetryEvent(
                source="entertainment",
                attempt=2,
                max_retries=3,
                delay_seconds=0,
                phase="server_hello",
            ),
            "Entertainment: retrying 2/3 now (server_hello)",
        ),
    ],
)
def test_a_retry_reads_well_in_a_log(event: RetryEvent, text: str) -> None:
    assert str(event) == text


@pytest.mark.asyncio
@pytest.mark.parametrize("limit", [0, 3])
async def test_handlers_learn_about_every_scheduled_retry(limit: int) -> None:
    events = make_events(limit)
    seen: list[RetryEvent] = []
    wildcard = AsyncMock()
    events.on("*", wildcard)

    @events.on_retry
    async def broken(event: RetryEvent) -> None:
        raise ValueError("observer failed")

    @events.on_retry
    async def record(event: RetryEvent) -> None:
        seen.append(event)

    with (
        patch.object(
            events._stream, "run_once", side_effect=httpx2.ConnectError("offline")
        ) as connect,
        patch.object(random, "uniform", return_value=0),
    ):
        async with asyncio.timeout(1):
            with pytest.raises(httpx2.ConnectError, match="offline"):
                await events.start(timeout_seconds=10)
        assert connect.await_count == limit + 1
        assert seen == [
            RetryEvent(
                source="sse", attempt=attempt, max_retries=limit, delay_seconds=0.0005
            )
            for attempt in range(1, limit + 1)
        ]

        events.off_retry(record)
        async with asyncio.timeout(1):
            with pytest.raises(httpx2.ConnectError):
                await events.start(timeout_seconds=10)
        assert connect.await_count == 2 * (limit + 1)
        assert len(seen) == limit

    wildcard.assert_not_awaited()
    await events.close()


@pytest.mark.asyncio
async def test_a_slow_handler_delays_nothing_and_ends_with_the_stream() -> None:
    events = make_events(limit=1)
    started, cancelled = asyncio.Event(), asyncio.Event()

    async def observe(event: RetryEvent) -> None:
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    assert events.on_retry(observe) is observe
    with patch.object(
        events._stream, "run_once", side_effect=httpx2.ConnectError("offline")
    ) as connect:
        async with asyncio.timeout(1):
            with pytest.raises(httpx2.ConnectError):
                await events.start(timeout_seconds=10)
            await started.wait()
    assert connect.await_count == 2
    assert not cancelled.is_set()

    await events.close()
    assert cancelled.is_set()
