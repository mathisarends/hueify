import pytest
from pydantic import SecretStr, ValidationError

from hueify import MissingCredentialsError
from hueify.credentials import HueBridgeCredentials, load_credentials

VALID_IP = "192.168.1.1"
VALID_APP_KEY = "a" * 20
VALID_CLIENT_KEY = "0123456789abcdef0123456789abcdef"
OTHER_IP = "192.168.1.10"
OTHER_APP_KEY = "b" * 20
OTHER_CLIENT_KEY = "fedcba9876543210fedcba9876543210"


class TestHueBridgeIpValidation:
    def _make(self, ip: str) -> HueBridgeCredentials:
        return HueBridgeCredentials(HUE_BRIDGE_IP=ip, HUE_APP_KEY=VALID_APP_KEY)

    def test_valid_ip(self):
        credentials = self._make(VALID_IP)
        assert credentials.hue_bridge_ip == VALID_IP

    def test_valid_ip_edge_cases(self):
        assert self._make("0.0.0.0").hue_bridge_ip == "0.0.0.0"
        assert self._make("255.255.255.255").hue_bridge_ip == "255.255.255.255"

    def test_invalid_ip_leading_whitespace(self):
        with pytest.raises(ValidationError, match="leading/trailing whitespace"):
            self._make(" 192.168.1.1")

    def test_invalid_ip_trailing_whitespace(self):
        with pytest.raises(ValidationError, match="leading/trailing whitespace"):
            self._make("192.168.1.1 ")

    def test_invalid_ip_too_few_parts(self):
        with pytest.raises(ValidationError, match="must have 4 parts"):
            self._make("192.168.1")

    def test_invalid_ip_too_many_parts(self):
        with pytest.raises(ValidationError, match="must have 4 parts"):
            self._make("192.168.1.1.1")

    def test_invalid_ip_part_out_of_range(self):
        with pytest.raises(ValidationError, match="between 0-255"):
            self._make("192.168.1.256")

    def test_invalid_ip_negative_part(self):
        with pytest.raises(ValidationError, match="between 0-255"):
            self._make("192.168.-1.1")

    def test_invalid_ip_non_numeric_parts(self):
        with pytest.raises(ValidationError, match="must be numeric"):
            self._make("192.168.abc.1")

    def test_invalid_ip_empty(self):
        with pytest.raises(ValidationError, match="cannot be empty"):
            self._make("")


class TestHueAppKeyValidation:
    def _make(self, app_key: str) -> HueBridgeCredentials:
        return HueBridgeCredentials(HUE_BRIDGE_IP=VALID_IP, HUE_APP_KEY=app_key)

    def test_valid_app_key(self):
        credentials = self._make(VALID_APP_KEY)
        assert credentials.hue_app_key == SecretStr(VALID_APP_KEY)

    def test_valid_app_key_exactly_min_length(self):
        key = "b" * 20
        assert self._make(key).hue_app_key == SecretStr(key)

    def test_valid_app_key_longer_than_min(self):
        key = "c" * 40
        assert self._make(key).hue_app_key == SecretStr(key)

    def test_invalid_app_key_too_short(self):
        with pytest.raises(ValidationError, match="at least 20 characters"):
            self._make("tooshort")

    def test_invalid_app_key_non_alphanumeric(self):
        with pytest.raises(ValidationError, match="alphanumeric"):
            self._make("a" * 19 + "!")

    def test_invalid_app_key_with_spaces(self):
        with pytest.raises(ValidationError, match="alphanumeric"):
            self._make("a" * 19 + " ")


class TestHueClientKeyValidation:
    def _make(self, client_key: str) -> HueBridgeCredentials:
        return HueBridgeCredentials(
            HUE_BRIDGE_IP=VALID_IP, HUE_APP_KEY=VALID_APP_KEY, HUE_CLIENT_KEY=client_key
        )

    def test_valid_client_key(self):
        assert self._make(VALID_CLIENT_KEY).hue_client_key == SecretStr(
            VALID_CLIENT_KEY
        )

    def test_uppercase_hexadecimal_is_a_client_key_too(self):
        key = VALID_CLIENT_KEY.upper()

        assert self._make(key).hue_client_key == SecretStr(key)

    def test_a_newline_copied_along_from_the_setup_output_is_stripped(self):
        assert self._make(f" {VALID_CLIENT_KEY}\n").hue_client_key == SecretStr(
            VALID_CLIENT_KEY
        )

    def test_a_truncated_key_is_refused(self):
        with pytest.raises(ValidationError, match="32 hexadecimal characters"):
            self._make(VALID_CLIENT_KEY[:-1])

    def test_a_key_that_is_not_hexadecimal_is_refused(self):
        with pytest.raises(ValidationError, match="32 hexadecimal characters"):
            self._make("z" * 32)

    def test_the_client_key_stays_optional(self, without_stored_credentials):
        credentials = HueBridgeCredentials(
            HUE_BRIDGE_IP=VALID_IP, HUE_APP_KEY=VALID_APP_KEY
        )

        assert credentials.hue_client_key is None


class TestSecretMasking:
    @pytest.mark.parametrize(
        "rendered", [repr, str, HueBridgeCredentials.model_dump_json]
    )
    def test_rendered_credentials_hide_both_keys(self, rendered):
        credentials = load_credentials(VALID_IP, VALID_APP_KEY, VALID_CLIENT_KEY)

        text = rendered(credentials)

        assert VALID_IP in text
        assert VALID_APP_KEY not in text
        assert VALID_CLIENT_KEY not in text


class TestCredentialSources:
    def test_blank_client_key_in_dotenv_is_optional(
        self, without_stored_credentials, tmp_path
    ):
        (tmp_path / ".env").write_text(
            f"HUE_BRIDGE_IP={VALID_IP}\nHUE_APP_KEY={VALID_APP_KEY}\nHUE_CLIENT_KEY=\n",
            encoding="utf-8",
        )

        assert load_credentials().hue_client_key is None

    @pytest.mark.parametrize(
        "source, expected_client_key",
        [("environment", None), ("dotenv", SecretStr(VALID_CLIENT_KEY))],
    )
    @pytest.mark.parametrize("explicit_ip", [True, False])
    def test_partial_sources_are_merged_before_validation(
        self,
        without_stored_credentials,
        monkeypatch,
        tmp_path,
        *,
        source,
        expected_client_key,
        explicit_ip,
    ):
        name, value = (
            ("HUE_APP_KEY", VALID_APP_KEY)
            if explicit_ip
            else ("HUE_BRIDGE_IP", VALID_IP)
        )
        if source == "environment":
            monkeypatch.setenv(name, value)
        else:
            (tmp_path / ".env").write_text(
                f"{name}={value}\nHUE_CLIENT_KEY={VALID_CLIENT_KEY}\n", encoding="utf-8"
            )
        credentials = (
            load_credentials(bridge_ip=VALID_IP)
            if explicit_ip
            else load_credentials(app_key=VALID_APP_KEY)
        )
        assert credentials.hue_bridge_ip == VALID_IP
        assert credentials.hue_app_key == SecretStr(VALID_APP_KEY)
        assert credentials.hue_client_key == expected_client_key

    def test_explicit_values_override_invalid_stored_values(
        self, without_stored_credentials, monkeypatch
    ):
        monkeypatch.setenv("HUE_BRIDGE_IP", "invalid")
        monkeypatch.setenv("HUE_APP_KEY", "invalid")
        assert load_credentials(VALID_IP, VALID_APP_KEY).hue_bridge_ip == VALID_IP

    def test_explicit_empty_values_are_validated(
        self, without_stored_credentials, monkeypatch
    ):
        monkeypatch.setenv("HUE_BRIDGE_IP", VALID_IP)
        monkeypatch.setenv("HUE_APP_KEY", VALID_APP_KEY)
        with pytest.raises(ValidationError):
            load_credentials(bridge_ip="")

    def test_invalid_optional_stored_key_is_not_silently_discarded(
        self, without_stored_credentials, monkeypatch
    ):
        monkeypatch.setenv("HUE_CLIENT_KEY", "invalid")
        with pytest.raises(ValidationError, match="32 hexadecimal"):
            load_credentials(VALID_IP, VALID_APP_KEY)

    def test_reads_credentials_from_a_dotenv_file(self, tmp_path, monkeypatch):
        (tmp_path / ".env").write_text(
            f"HUE_BRIDGE_IP={OTHER_IP}\nHUE_APP_KEY={OTHER_APP_KEY}\n",
            encoding="utf-8",
        )
        monkeypatch.delenv("HUE_BRIDGE_IP", raising=False)
        monkeypatch.delenv("HUE_APP_KEY", raising=False)
        monkeypatch.chdir(tmp_path)

        credentials = load_credentials()

        assert credentials.hue_bridge_ip == OTHER_IP
        assert credentials.hue_app_key == SecretStr(OTHER_APP_KEY)

    def test_environment_overrides_the_dotenv_file(self, tmp_path, monkeypatch):
        (tmp_path / ".env").write_text(
            f"HUE_BRIDGE_IP={OTHER_IP}\nHUE_APP_KEY={OTHER_APP_KEY}\n",
            encoding="utf-8",
        )
        monkeypatch.setenv("HUE_BRIDGE_IP", VALID_IP)
        monkeypatch.setenv("HUE_APP_KEY", VALID_APP_KEY)
        monkeypatch.chdir(tmp_path)

        credentials = load_credentials()

        assert credentials.hue_bridge_ip == VALID_IP
        assert credentials.hue_app_key == SecretStr(VALID_APP_KEY)

    def test_the_stored_client_key_survives_an_explicit_bridge_ip(self, monkeypatch):
        monkeypatch.setenv("HUE_BRIDGE_IP", VALID_IP)
        monkeypatch.setenv("HUE_APP_KEY", VALID_APP_KEY)
        monkeypatch.setenv("HUE_CLIENT_KEY", VALID_CLIENT_KEY)

        credentials = load_credentials(bridge_ip=OTHER_IP)

        assert credentials.hue_bridge_ip == OTHER_IP
        assert credentials.hue_client_key == SecretStr(VALID_CLIENT_KEY)

    def test_an_explicit_client_key_wins_over_the_stored_one(self, monkeypatch):
        monkeypatch.setenv("HUE_BRIDGE_IP", VALID_IP)
        monkeypatch.setenv("HUE_APP_KEY", VALID_APP_KEY)
        monkeypatch.setenv("HUE_CLIENT_KEY", VALID_CLIENT_KEY)

        credentials = load_credentials(client_key=OTHER_CLIENT_KEY)

        assert credentials.hue_client_key == SecretStr(OTHER_CLIENT_KEY)

    def test_explicit_credentials_carry_a_client_key_without_an_environment(
        self, without_stored_credentials
    ):
        credentials = load_credentials(VALID_IP, VALID_APP_KEY, VALID_CLIENT_KEY)

        assert credentials.hue_client_key == SecretStr(VALID_CLIENT_KEY)


class TestMissingCredentials:
    def test_load_credentials_points_to_the_setup_function(
        self, without_stored_credentials
    ):
        with pytest.raises(
            MissingCredentialsError, match=r"hueify\.onboarding\.setup\(\)"
        ):
            load_credentials()

    def test_load_credentials_names_the_variables_to_set(
        self, without_stored_credentials
    ):
        with pytest.raises(MissingCredentialsError) as error:
            load_credentials()

        assert "HUE_BRIDGE_IP" in str(error.value)
        assert "HUE_APP_KEY" in str(error.value)

    def test_explicit_credentials_need_no_environment(self, without_stored_credentials):
        credentials = load_credentials(VALID_IP, VALID_APP_KEY)

        assert credentials.hue_bridge_ip == VALID_IP
        assert credentials.hue_app_key == SecretStr(VALID_APP_KEY)
