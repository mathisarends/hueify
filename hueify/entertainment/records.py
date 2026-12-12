"""Decode DTLS records and the complete handshake messages they carry."""

import logging
from dataclasses import dataclass

from hueify.errors import EntertainmentError

logger = logging.getLogger(__name__)

DTLS_1_2 = 0xFEFD
RECORD_HEADER_LENGTH = 13
HANDSHAKE_HEADER_LENGTH = 12


@dataclass(frozen=True, slots=True)
class Record:
    content_type: int
    epoch: int
    sequence: int
    fragment: bytes


@dataclass(frozen=True, slots=True)
class HandshakeMessage:
    type: int
    message_seq: int
    body: bytes
    raw: bytes


def parse_records(datagram: bytes) -> list[Record]:
    records: list[Record] = []
    offset = 0
    while offset + RECORD_HEADER_LENGTH <= len(datagram):
        length = int.from_bytes(datagram[offset + 11 : offset + 13], "big")
        start = offset + RECORD_HEADER_LENGTH
        end = start + length
        if end > len(datagram):
            logger.debug("Discarding a truncated DTLS record of %d bytes", length)
            break
        records.append(
            Record(
                content_type=datagram[offset],
                epoch=int.from_bytes(datagram[offset + 3 : offset + 5], "big"),
                sequence=int.from_bytes(datagram[offset + 5 : offset + 11], "big"),
                fragment=datagram[start:end],
            )
        )
        offset = end
    return records


def parse_handshake_messages(fragment: bytes) -> list[HandshakeMessage]:
    messages: list[HandshakeMessage] = []
    offset = 0
    while offset + HANDSHAKE_HEADER_LENGTH <= len(fragment):
        length = int.from_bytes(fragment[offset + 1 : offset + 4], "big")
        fragment_offset = int.from_bytes(fragment[offset + 6 : offset + 9], "big")
        fragment_length = int.from_bytes(fragment[offset + 9 : offset + 12], "big")
        if fragment_offset != 0 or fragment_length != length:
            raise EntertainmentError(
                "The bridge fragmented its DTLS handshake, which hueify does not "
                "reassemble"
            )

        end = offset + HANDSHAKE_HEADER_LENGTH + length
        if end > len(fragment):
            logger.debug("Discarding a truncated handshake message")
            break
        messages.append(
            HandshakeMessage(
                type=fragment[offset],
                message_seq=int.from_bytes(fragment[offset + 4 : offset + 6], "big"),
                body=fragment[offset + HANDSHAKE_HEADER_LENGTH : end],
                raw=fragment[offset:end],
            )
        )
        offset = end
    return messages
