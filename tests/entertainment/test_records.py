import pytest

from hueify import EntertainmentError
from hueify.entertainment.dtls import ContentType, HandshakeType
from hueify.entertainment.records import parse_handshake_messages, parse_records
from tests.entertainment.bridge import handshake_message, record


class TestParseRecords:
    def test_reads_the_fields_of_one_record(self) -> None:
        [parsed] = parse_records(record(ContentType.ALERT, 1, 258, b"\x02\x28"))

        assert parsed.content_type == ContentType.ALERT
        assert parsed.epoch == 1
        assert parsed.sequence == 258
        assert parsed.fragment == b"\x02\x28"

    def test_splits_records_that_share_one_datagram(self) -> None:
        datagram = record(ContentType.HANDSHAKE, 0, 0, b"first") + record(
            ContentType.HANDSHAKE, 0, 1, b"second"
        )

        assert [parsed.fragment for parsed in parse_records(datagram)] == [
            b"first",
            b"second",
        ]

    def test_drops_a_record_that_claims_more_than_arrived(self) -> None:
        truncated = record(ContentType.HANDSHAKE, 0, 0, b"payload")[:-3]

        assert parse_records(truncated) == []

    def test_ignores_trailing_bytes_that_cannot_hold_a_header(self) -> None:
        datagram = record(ContentType.HANDSHAKE, 0, 0, b"payload") + b"\x16\x00"

        assert len(parse_records(datagram)) == 1


class TestParseHandshakeMessages:
    def test_reads_the_messages_of_one_fragment(self) -> None:
        fragment = handshake_message(
            HandshakeType.SERVER_HELLO, 1, b"body"
        ) + handshake_message(HandshakeType.SERVER_HELLO_DONE, 2, b"")

        first, second = parse_handshake_messages(fragment)

        assert (first.type, first.message_seq, first.body) == (
            HandshakeType.SERVER_HELLO,
            1,
            b"body",
        )
        assert second.type == HandshakeType.SERVER_HELLO_DONE
        assert second.raw == handshake_message(HandshakeType.SERVER_HELLO_DONE, 2, b"")

    def test_refuses_a_message_split_across_records(self) -> None:
        fragmented = bytearray(
            handshake_message(HandshakeType.SERVER_HELLO, 1, b"body")
        )
        fragment_length_low_byte = 11
        fragmented[fragment_length_low_byte] = 2

        with pytest.raises(EntertainmentError, match="fragmented"):
            parse_handshake_messages(bytes(fragmented))

    def test_drops_a_message_that_claims_more_than_arrived(self) -> None:
        truncated = handshake_message(HandshakeType.SERVER_HELLO, 1, b"body")[:-2]

        assert parse_handshake_messages(truncated) == []
