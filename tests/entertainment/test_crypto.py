import pytest

from hueify.entertainment.crypto import RecordAuthenticationError, SessionKeys
from hueify.entertainment.dtls import ContentType

PSK = bytes.fromhex("0123456789abcdef0123456789abcdef")
CLIENT_RANDOM = bytes(range(32))
SERVER_RANDOM = bytes(range(32, 64))
EXPLICIT_NONCE_LENGTH = 8


@pytest.fixture
def keys() -> SessionKeys:
    return SessionKeys.derive(PSK, CLIENT_RANDOM, SERVER_RANDOM)


class TestSessionKeys:
    def test_derives_distinct_protection_per_direction(self, keys: SessionKeys) -> None:
        client = keys.client_protection()
        server = keys.server_protection()
        assert client.protect(
            ContentType.APPLICATION_DATA, epoch=1, sequence=0, plaintext=b"frame"
        ) != server.protect(
            ContentType.APPLICATION_DATA, epoch=1, sequence=0, plaintext=b"frame"
        )

    def test_is_reproducible_from_the_same_handshake(self, keys: SessionKeys) -> None:
        assert SessionKeys.derive(PSK, CLIENT_RANDOM, SERVER_RANDOM) == keys

    def test_a_different_client_key_derives_different_keys(
        self, keys: SessionKeys
    ) -> None:
        other = SessionKeys.derive(b"\x00" * 16, CLIENT_RANDOM, SERVER_RANDOM)

        assert other.client_protection().protect(
            ContentType.APPLICATION_DATA, epoch=1, sequence=0, plaintext=b"frame"
        ) != keys.client_protection().protect(
            ContentType.APPLICATION_DATA, epoch=1, sequence=0, plaintext=b"frame"
        )

    def test_the_randoms_are_not_interchangeable(self, keys: SessionKeys) -> None:
        swapped = SessionKeys.derive(PSK, SERVER_RANDOM, CLIENT_RANDOM)

        assert swapped.client_finished(b"transcript") != keys.client_finished(
            b"transcript"
        )

    def test_a_changed_transcript_changes_the_proof(self, keys: SessionKeys) -> None:
        assert keys.client_finished(b"a") != keys.client_finished(b"b")


class TestBridgeInteroperability:
    """Fixed answers from OpenSSL TLS1-PRF (SHA-256) and AES-GCM.

    The simulated bridge also uses SessionKeys.derive, so a round trip alone
    would miss swapped randoms, write keys or IVs. The vectors use the randoms
    above and the pure PSK premaster format from RFC 4279 section 2.
    """

    def test_both_finished_messages_match_the_handshake(
        self, keys: SessionKeys
    ) -> None:
        assert keys.client_finished(b"transcript") == bytes.fromhex(
            "2cab3851f35e20a4d350a900"
        )
        assert keys.server_finished(b"transcript") == bytes.fromhex(
            "777bfd6f648aff527a713600"
        )

    def test_a_short_psk_sets_both_premaster_lengths(self) -> None:
        # OpenSSL input for this key was 0002 0000 0002 aabb.
        keys = SessionKeys.derive(b"\xaa\xbb", CLIENT_RANDOM, SERVER_RANDOM)
        assert keys.client_finished(b"transcript") == bytes.fromhex(
            "dfd401e1d50b60463f26bb12"
        )

    def test_client_writes_the_expected_application_record(
        self, keys: SessionKeys
    ) -> None:
        fragment = keys.client_protection().protect(
            ContentType.APPLICATION_DATA, epoch=1, sequence=3, plaintext=b"frame"
        )
        assert fragment == bytes.fromhex(
            "0001000000000003 fbab40bef1 8e2654f508553a588ab9229f131ebba4"
        )

    def test_client_reads_the_bridge_handshake_record(self, keys: SessionKeys) -> None:
        fragment = bytes.fromhex(
            "0001000000000000 c8c07772a75c020a 2c4257d92e630acbdd1eb82c1f36ba89"
        )
        assert (
            keys.server_protection().unprotect(ContentType.HANDSHAKE, fragment)
            == b"finished"
        )


class TestRecordProtection:
    def test_the_other_side_reads_back_what_was_written(
        self, keys: SessionKeys
    ) -> None:
        fragment = keys.client_protection().protect(
            ContentType.APPLICATION_DATA, epoch=1, sequence=3, plaintext=b"frame"
        )
        plaintext = keys.client_protection().unprotect(
            ContentType.APPLICATION_DATA, fragment
        )

        assert plaintext == b"frame"

    def test_the_fragment_carries_its_epoch_and_sequence_in_front(
        self, keys: SessionKeys
    ) -> None:
        fragment = keys.client_protection().protect(
            ContentType.APPLICATION_DATA, epoch=1, sequence=258, plaintext=b"frame"
        )

        assert fragment[:EXPLICIT_NONCE_LENGTH] == b"\x00\x01\x00\x00\x00\x00\x01\x02"

    def test_ciphertext_and_tag_are_added_to_the_plaintext(
        self, keys: SessionKeys
    ) -> None:
        fragment = keys.client_protection().protect(
            ContentType.APPLICATION_DATA, epoch=1, sequence=0, plaintext=b"frame"
        )

        assert len(fragment) == EXPLICIT_NONCE_LENGTH + len(b"frame") + 16
        assert b"frame" not in fragment

    def test_every_record_is_encrypted_differently(self, keys: SessionKeys) -> None:
        protection = keys.client_protection()
        first = protection.protect(
            ContentType.APPLICATION_DATA, epoch=1, sequence=0, plaintext=b"frame"
        )
        second = protection.protect(
            ContentType.APPLICATION_DATA, epoch=1, sequence=1, plaintext=b"frame"
        )

        assert first != second

    def test_the_wrong_key_cannot_read_it(self, keys: SessionKeys) -> None:
        fragment = keys.client_protection().protect(
            ContentType.APPLICATION_DATA, epoch=1, sequence=0, plaintext=b"frame"
        )

        with pytest.raises(RecordAuthenticationError):
            keys.server_protection().unprotect(ContentType.APPLICATION_DATA, fragment)

    def test_the_content_type_is_authenticated_too(self, keys: SessionKeys) -> None:
        fragment = keys.client_protection().protect(
            ContentType.HANDSHAKE, epoch=1, sequence=0, plaintext=b"frame"
        )

        with pytest.raises(RecordAuthenticationError):
            keys.client_protection().unprotect(ContentType.APPLICATION_DATA, fragment)

    def test_a_tampered_record_does_not_decrypt(self, keys: SessionKeys) -> None:
        fragment = bytearray(
            keys.client_protection().protect(
                ContentType.APPLICATION_DATA, epoch=1, sequence=0, plaintext=b"frame"
            )
        )
        fragment[-1] ^= 0xFF

        with pytest.raises(RecordAuthenticationError):
            keys.client_protection().unprotect(
                ContentType.APPLICATION_DATA, bytes(fragment)
            )

    def test_a_fragment_that_cannot_hold_a_record_is_refused(
        self, keys: SessionKeys
    ) -> None:
        with pytest.raises(ValueError, match="too short"):
            keys.client_protection().unprotect(ContentType.APPLICATION_DATA, b"short")
