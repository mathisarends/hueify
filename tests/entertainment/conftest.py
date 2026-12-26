import pytest

# smelt: ignore-next[api/forbidden-module-import] -- The DTLS and stream tests share these shortened handshake timeouts.
from hueify.entertainment import dtls


@pytest.fixture
def impatient_handshake(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dtls, "_FLIGHT_TIMEOUT_SECONDS", 0.02)
    monkeypatch.setattr(dtls, "_FLIGHT_ATTEMPTS", 3)
    monkeypatch.setattr(dtls, "_SERVER_FINISHED_TIMEOUT_SECONDS", 0.2)
