import json
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from uuid import UUID

import httpx2
import pytest
import pytest_asyncio

from hueify import Hue


@dataclass(slots=True)
class Wire:
    """A bridge that answers with prepared replies and records every request."""

    requests: list[httpx2.Request] = field(default_factory=list)
    replies: list[httpx2.Response | httpx2.RequestError] = field(default_factory=list)

    def respond(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        reply = self.replies.pop(0)
        if isinstance(reply, httpx2.RequestError):
            raise reply
        return reply

    def send(self, *data: dict, error: str | None = None) -> None:
        errors = [] if error is None else [{"description": error}]
        self.replies.append(httpx2.Response(200, json={"data": data, "errors": errors}))

    @property
    def methods(self) -> list[str]:
        return [request.method for request in self.requests]

    @property
    def paths(self) -> list[str]:
        prefix = "/clip/v2/resource"
        return [
            request.url.path.removeprefix(prefix).lstrip("/")
            for request in self.requests
        ]

    @property
    def written(self) -> list[dict]:
        return [json.loads(item.content) for item in self.requests if item.content]


@pytest.fixture
def wire() -> Wire:
    return Wire()


@pytest_asyncio.fixture
async def hue(wire: Wire) -> AsyncIterator[Hue]:
    async with Hue(
        "192.0.2.1", "a" * 40, transport=httpx2.MockTransport(wire.respond)
    ) as client:
        yield client
    assert not wire.replies, "Prepared replies were not requested"


@pytest.fixture
def without_stored_credentials(tmp_path, monkeypatch) -> None:
    """Hide the environment and any ``.env`` in the working directory."""
    monkeypatch.delenv("HUE_BRIDGE_IP", raising=False)
    monkeypatch.delenv("HUE_APP_KEY", raising=False)
    monkeypatch.delenv("HUE_CLIENT_KEY", raising=False)
    monkeypatch.chdir(tmp_path)


@pytest.fixture
def lamp() -> dict:
    return {
        "type": "light",
        "id": str(UUID(int=1)),
        "metadata": {"name": "Desk"},
        "owner": {"rid": str(UUID(int=2)), "rtype": "device"},
        "on": {"on": True},
        "dimming": {"brightness": 35},
        "color_temperature": {"mirek": 370, "mirek_valid": True},
    }


@pytest.fixture
def office() -> dict:
    return {
        "type": "room",
        "id": str(UUID(int=3)),
        "metadata": {"name": "Office", "archetype": "office"},
        "children": [{"rid": str(UUID(int=2)), "rtype": "device"}],
        "services": [{"rid": str(UUID(int=4)), "rtype": "grouped_light"}],
    }
