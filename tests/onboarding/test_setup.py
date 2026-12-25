import builtins
import signal
from unittest.mock import patch

import pytest
from pydantic import SecretStr

from hueify.credentials import HueBridgeCredentials, load_credentials
from hueify.onboarding import (
    DiscoveredBridge,
    RegisteredApp,
    discovery,
    registration,
    setup,
)

BRIDGE_A = DiscoveredBridge(id="a1", internalipaddress="192.168.1.10")
BRIDGE_B = DiscoveredBridge(id="b2", internalipaddress="192.168.1.20")
APP_KEY = "the-app-key-that-is-long-enough"
CLIENT_KEY = "0123456789abcdef0123456789abcdef"


@pytest.fixture
def discover():
    with patch.object(
        discovery, "discover_bridges", return_value=[BRIDGE_A]
    ) as discover:
        yield discover


@pytest.fixture
def register():
    app = RegisteredApp(app_key=APP_KEY, client_key=CLIENT_KEY)
    with patch.object(registration, "register_app_key", return_value=app) as register:
        yield register


def test_single_bridge_only_prompts_for_the_link_button(discover, register) -> None:
    with patch.object(builtins, "input") as user_input:
        credentials = setup()

    user_input.assert_called_once_with()
    assert credentials.hue_bridge_ip == BRIDGE_A.internalipaddress


def test_reprompts_on_invalid_choices(discover, register) -> None:
    discover.return_value = [BRIDGE_A, BRIDGE_B]
    with patch.object(
        builtins, "input", side_effect=["abc", "5", "2", ""]
    ) as user_input:
        credentials = setup()

    assert credentials.hue_bridge_ip == BRIDGE_B.internalipaddress
    assert user_input.call_count == 4
    register.assert_awaited_once_with(BRIDGE_B.internalipaddress)


def test_ctrl_c_at_the_prompt_stops_before_registering(discover, register) -> None:
    def interrupt() -> None:
        signal.raise_signal(signal.SIGINT)

    with (
        patch.object(builtins, "input", side_effect=interrupt),
        pytest.raises(KeyboardInterrupt),
    ):
        setup()

    register.assert_not_awaited()


def test_setup_returns_the_discovered_and_registered_credentials(
    discover, register
) -> None:
    with patch.object(builtins, "input"):
        credentials = setup()

    discover.assert_awaited_once()
    register.assert_awaited_once_with(BRIDGE_A.internalipaddress)
    assert isinstance(credentials, HueBridgeCredentials)
    assert credentials.hue_bridge_ip == BRIDGE_A.internalipaddress
    assert credentials.hue_app_key == SecretStr(APP_KEY)
    assert credentials.hue_client_key == SecretStr(CLIENT_KEY)


def test_setup_writes_nothing_and_prints_the_variables(
    discover, register, capsys, tmp_path, monkeypatch
) -> None:
    monkeypatch.chdir(tmp_path)
    with patch.object(builtins, "input"):
        setup()

    assert list(tmp_path.iterdir()) == []
    printed = capsys.readouterr().out
    assert f"HUE_BRIDGE_IP={BRIDGE_A.internalipaddress}" in printed
    assert f"HUE_APP_KEY={APP_KEY}" in printed
    assert f"HUE_CLIENT_KEY={CLIENT_KEY}" in printed


def test_the_printed_variables_work_as_a_dotenv_file(
    discover, register, capsys, tmp_path, without_stored_credentials
) -> None:
    with patch.object(builtins, "input"):
        credentials = setup()
    printed = capsys.readouterr().out.splitlines()
    variables = [line.strip() for line in printed if line.startswith("  HUE_")]
    (tmp_path / ".env").write_text("\n".join(variables), encoding="utf-8")

    assert load_credentials() == credentials


def test_setup_reports_missing_streaming_credentials(
    discover, register, capsys, without_stored_credentials
) -> None:
    register.return_value = RegisteredApp(app_key=APP_KEY)
    with patch.object(builtins, "input"):
        credentials = setup()

    assert credentials.hue_client_key is None
    printed = capsys.readouterr().out
    assert "HUE_CLIENT_KEY=" not in printed
    assert "streaming is unavailable" in printed
