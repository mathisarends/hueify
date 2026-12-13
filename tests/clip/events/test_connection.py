import asyncio

import pytest

from hueify.clip.events.connection import StreamConnection


class TestState:
    def test_starts_disconnected(self) -> None:
        connection = StreamConnection()

        assert connection.connected is False
        assert connection.last_event_at is None

    @pytest.mark.asyncio
    async def test_since_marks_the_start_of_the_current_state(self) -> None:
        connection = StreamConnection()
        disconnected_since = connection.since

        connection.opened()

        assert connection.since > disconnected_since

    @pytest.mark.asyncio
    async def test_record_event_timestamps_the_last_sign_of_life(self) -> None:
        connection = StreamConnection()

        connection.record_event()

        assert connection.last_event_at is not None


class TestNotifications:
    @pytest.mark.asyncio
    async def test_a_watch_sees_the_current_state_and_every_change_once(self) -> None:
        connection = StreamConnection()
        async with asyncio.timeout(1), connection.watch() as changes:
            connection.opened()
            connection.opened()
            connection.closed()
            connection.closed()
            connection.close_watches()
            seen = [status.connected async for status in changes]

        assert seen == [False, True, False]


class TestWaitConnected:
    @pytest.mark.asyncio
    async def test_zero_timeout_reports_an_open_connection(self) -> None:
        connection = StreamConnection()
        connection.opened()

        assert await connection.wait_connected(timeout_seconds=0) is True

    @pytest.mark.asyncio
    async def test_returns_false_when_the_connection_never_opens(self) -> None:
        connection = StreamConnection()

        assert await connection.wait_connected(timeout_seconds=0.01) is False

    @pytest.mark.asyncio
    async def test_returns_true_once_the_connection_opens(self) -> None:
        connection = StreamConnection()
        waiting = asyncio.create_task(connection.wait_connected(timeout_seconds=1))
        await asyncio.sleep(0)

        connection.opened()

        assert await asyncio.wait_for(waiting, timeout=2) is True

    @pytest.mark.asyncio
    async def test_waits_again_after_the_connection_drops(self) -> None:
        connection = StreamConnection()
        connection.opened()
        connection.closed()

        assert await connection.wait_connected(timeout_seconds=0.01) is False
