import pytest

from hueify.entertainment import (  # smelt: ignore[api/forbidden-module-import] -- Shared DTLS timers.
    dtls,
)


@pytest.fixture
def impatient_handshake(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dtls, "_FLIGHT_TIMEOUT_SECONDS", 0.02)
    monkeypatch.setattr(dtls, "_FLIGHT_ATTEMPTS", 3)
    monkeypatch.setattr(dtls, "_SERVER_FINISHED_TIMEOUT_SECONDS", 0.2)
