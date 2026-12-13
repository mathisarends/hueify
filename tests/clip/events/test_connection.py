import asyncio

import pytest

from hueify.clip.events.connection import StreamConnection


class TestState:
    @pytest.mark.asyncio
    async def test_since_marks_the_start_of_the_current_state(self) -> None:
        connection = StreamConnection()
        disconnected_since = connection.since

        connection.opened()

        assert connection.since > disconnected_since


class TestWatch:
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
    async def test_waits_for_the_next_connection_after_a_drop(self) -> None:
        connection = StreamConnection()
        connection.opened()
        connection.closed()
        assert await connection.wait_connected(timeout_seconds=0.01) is False

        waiting = asyncio.create_task(connection.wait_connected(timeout_seconds=1))
        await asyncio.sleep(0)
        assert not waiting.done()
        connection.opened()
        assert await asyncio.wait_for(waiting, timeout=2) is True
