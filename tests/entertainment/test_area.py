from typing import assert_type
from uuid import UUID

import pytest

from hueify import EntertainmentArea, EntertainmentStream, Hue
from hueify.clip.models import EntertainmentConfiguration


@pytest.mark.asyncio
async def test_area_uses_discovery_and_fresh_reads(hue: Hue, wire) -> None:
    data = {
        "id": str(UUID(int=4)),
        "type": "entertainment_configuration",
        "metadata": {"name": "TV"},
    }
    wire.send(data)
    area = assert_type(await hue.entertainment.by_name("TV"), EntertainmentArea)
    wire.send({**data, "status": "active"})
    state = assert_type(await area.read(), EntertainmentConfiguration)
    assert state.is_streaming
    assert wire.paths == [
        "entertainment_configuration",
        f"entertainment_configuration/{area.id}",
    ]


@pytest.mark.asyncio
async def test_binding_a_stream_does_not_open_it() -> None:
    async with Hue("192.0.2.1", "a" * 40, "f" * 32) as client:
        area = client.entertainment.by_id(UUID(int=1))
        stream = assert_type(area.stream(rate=30), EntertainmentStream)
        assert stream.rate == 30
        assert not stream.sending
