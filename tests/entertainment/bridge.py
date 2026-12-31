import asyncio
import struct
from collections.abc import AsyncIterator, Callable, Iterable
from contextlib import asynccontextmanager, closing

# smelt: ignore[api/forbidden-module-import] -- The fake bridge derives its keys with the client's key schedule.
from hueify.entertainment.crypto import (
    RecordAuthenticationError,
    RecordProtection,
    SessionKeys,
)

# smelt: ignore[api/forbidden-module-import] -- The fake bridge answers with the client's DTLS constants.
from hueify.entertainment.dtls import (
    CIPHER_SUITE,
    ContentType,
    HandshakeType,
)

# smelt: ignore[api/forbidden-module-import] -- The fake bridge reads and writes records with the client's codec.
from hueify.entertainment.records import (
    Record,
    parse_handshake_messages,
    parse_records,
)

CLIENT_KEY = "0123456789abcdef0123456789abcdef"
APP_KEY = "the-app-key-that-is-long-enough"
COOKIE = bytes.fromhex("cafebabe")
RANDOM_LENGTH = 32
DTLS_1_2 = b"\xfe\xfd"
NO_SESSION_ID = b"\x00"
NULL_COMPRESSION = b"\x00"

CLOSE_NOTIFY = 0
BAD_RECORD_MAC = 20
INTERNAL_ERROR = 80
FATAL = 2

type DeliverServerHello = Callable[[bytes, bytes], Iterable[bytes]]


def in_order(hello: bytes, done: bytes) -> tuple[bytes, ...]:
    return hello, done


class FakeBridge(asyncio.DatagramProtocol):
    def __init__(
        self,
        client_key: str = CLIENT_KEY,
        hellos_to_drop: int = 0,
        alert_after_handshake: int | None = None,
        finished_to_drop: int = 0,
        *,
        hello_dones_to_drop: int = 0,
        deliver_server_hello: DeliverServerHello = in_order,
    ) -> None:
        self._psk = bytes.fromhex(client_key)
        self._hellos_to_drop = hellos_to_drop
        self._alert_after_handshake = alert_after_handshake
        self._finished_to_drop = finished_to_drop
        self._hello_dones_to_drop = hello_dones_to_drop
        self._deliver_server_hello = deliver_server_hello
        self.finished_sent = 0
        self._received_sequences: set[int] = set()
        self._finished_message: bytes | None = None

        self.frames: list[bytes] = []
        self.identity: bytes | None = None
        self.client_finished_verified: bool | None = None
        self.handshake_complete = asyncio.Event()
        self.frame_received = asyncio.Event()

        self._transport: asyncio.DatagramTransport | None = None
        self._peer: object = None
        self._transcript = bytearray()
        self._server_random = bytes(range(100, 100 + RANDOM_LENGTH))
        self._keys: SessionKeys | None = None
        self._client_protection: RecordProtection | None = None
        self._server_protection: RecordProtection | None = None
        self._epoch = 0
        self._sequence = 0
        self._message_seq = 0

    @asynccontextmanager
    async def listen(self) -> AsyncIterator[int]:
        loop = asyncio.get_running_loop()
        transport, _ = await loop.create_datagram_endpoint(
            lambda: self, local_addr=("127.0.0.1", 0)
        )
        with closing(transport):
            yield transport.get_extra_info("socket").getsockname()[1]

    async def wait_for_frames(
        self, count: int, timeout_seconds: float = 2.0
    ) -> list[bytes]:
        async with asyncio.timeout(timeout_seconds):
            while len(self.frames) < count:
                self.frame_received.clear()
                await self.frame_received.wait()
        return list(self.frames)

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        assert isinstance(transport, asyncio.DatagramTransport)
        self._transport = transport

    def datagram_received(self, data: bytes, addr: object) -> None:
        self._peer = addr
        for record in parse_records(data):
            fragment = self._read(record)
            if fragment is None:
                continue
            if record.content_type == ContentType.HANDSHAKE:
                for message in parse_handshake_messages(fragment):
                    self._handle_handshake(message.type, message.body, message.raw)
            elif record.content_type == ContentType.APPLICATION_DATA:
                self.frames.append(fragment)
                self.frame_received.set()

    def _handle_handshake(self, message_type: int, body: bytes, raw: bytes) -> None:
        if message_type != HandshakeType.CLIENT_HELLO:
            sequence = int.from_bytes(raw[4:6], "big")
            if sequence in self._received_sequences:
                if message_type == HandshakeType.FINISHED and self._finished_message:
                    self._send_record(ContentType.HANDSHAKE, self._finished_message)
                return
            self._received_sequences.add(sequence)
        if message_type == HandshakeType.CLIENT_HELLO:
            self._handle_client_hello(body, raw)
        elif message_type == HandshakeType.CLIENT_KEY_EXCHANGE:
            self.identity = body[2:]
            self._transcript.extend(raw)
        elif message_type == HandshakeType.FINISHED:
            self._handle_client_finished(body, raw)

    def _handle_client_hello(self, body: bytes, raw: bytes) -> None:
        cookie_length = body[2 + RANDOM_LENGTH + 1]
        if cookie_length == 0:
            self._send_handshake(
                HandshakeType.HELLO_VERIFY_REQUEST,
                DTLS_1_2 + bytes([len(COOKIE)]) + COOKIE,
            )
            return

        if self._hellos_to_drop > 0:
            self._hellos_to_drop -= 1
            return

        self._start_the_transcript_over_with(raw)
        client_random = body[2 : 2 + RANDOM_LENGTH]
        self._keys = SessionKeys.derive(self._psk, client_random, self._server_random)
        self._client_protection = self._keys.client_protection()
        self._server_protection = self._keys.server_protection()

        self._send_server_hello()

    def _start_the_transcript_over_with(self, repeated_hello: bytes) -> None:
        self._transcript = bytearray(repeated_hello)
        self._message_seq = 1

    def _handle_client_finished(self, verify_data: bytes, raw: bytes) -> None:
        assert self._keys is not None
        expected = self._keys.client_finished(bytes(self._transcript))
        self.client_finished_verified = verify_data == expected
        if not self.client_finished_verified:
            self._send_alert(BAD_RECORD_MAC)
            return

        self._transcript.extend(raw)
        self._send_record(ContentType.CHANGE_CIPHER_SPEC, b"\x01")
        self._epoch = 1
        self._sequence = 0
        self._send_handshake(
            HandshakeType.FINISHED,
            self._keys.server_finished(bytes(self._transcript)),
        )
        self.handshake_complete.set()
        if self._alert_after_handshake is not None:
            self._send_alert(self._alert_after_handshake)

    def _send_server_hello(self) -> None:
        assert self._transport is not None
        hello = self._server_flight_record(
            HandshakeType.SERVER_HELLO, self._server_hello()
        )
        done = self._server_flight_record(HandshakeType.SERVER_HELLO_DONE, b"")
        datagrams = self._deliver_server_hello(hello, done)
        if self._hello_dones_to_drop > 0:
            self._hello_dones_to_drop -= 1
            datagrams = [hello]
        for datagram in datagrams:
            self._transport.sendto(datagram, self._peer)

    def _server_flight_record(self, message_type: int, body: bytes) -> bytes:
        message = handshake_message(message_type, self._message_seq, body)
        datagram = record(ContentType.HANDSHAKE, 0, self._sequence, message)
        self._transcript.extend(message)
        self._message_seq += 1
        self._sequence += 1
        return datagram

    def _server_hello(self) -> bytes:
        return (
            DTLS_1_2
            + self._server_random
            + NO_SESSION_ID
            + CIPHER_SUITE
            + NULL_COMPRESSION
        )

    def _send_handshake(self, message_type: int, body: bytes) -> None:
        message = handshake_message(message_type, self._message_seq, body)
        self._message_seq += 1
        self._send_record(ContentType.HANDSHAKE, message)

    def _send_alert(self, description: int) -> None:
        self._send_record(ContentType.ALERT, bytes([FATAL, description]))

    def _send_record(self, content_type: int, payload: bytes) -> None:
        assert self._transport is not None
        if (
            content_type == ContentType.HANDSHAKE
            and payload[0] == HandshakeType.FINISHED
        ):
            self._finished_message = payload
            self.finished_sent += 1
            if self._finished_to_drop:
                self._finished_to_drop -= 1
                return
        fragment = payload
        if self._epoch > 0:
            assert self._server_protection is not None
            fragment = self._server_protection.protect(
                content_type,
                epoch=self._epoch,
                sequence=self._sequence,
                plaintext=payload,
            )
        header = (
            bytes([content_type])
            + DTLS_1_2
            + self._epoch.to_bytes(2, "big")
            + self._sequence.to_bytes(6, "big")
            + len(fragment).to_bytes(2, "big")
        )
        self._sequence += 1
        self._transport.sendto(header + fragment, self._peer)

    def _read(self, record: Record) -> bytes | None:
        if record.epoch == 0:
            return record.fragment
        if self._client_protection is None:
            return None
        try:
            return self._client_protection.unprotect(
                record.content_type, record.fragment
            )
        except RecordAuthenticationError:
            self._reject_a_record_sealed_with_another_client_key()
            return None

    def _reject_a_record_sealed_with_another_client_key(self) -> None:
        self._send_alert(BAD_RECORD_MAC)


def record(content_type: int, epoch: int, sequence: int, fragment: bytes) -> bytes:
    return (
        bytes([content_type])
        + DTLS_1_2
        + epoch.to_bytes(2, "big")
        + sequence.to_bytes(6, "big")
        + len(fragment).to_bytes(2, "big")
        + fragment
    )


def handshake_message(message_type: int, message_seq: int, body: bytes) -> bytes:
    return (
        bytes([message_type])
        + len(body).to_bytes(3, "big")
        + message_seq.to_bytes(2, "big")
        + (0).to_bytes(3, "big")
        + len(body).to_bytes(3, "big")
        + body
    )


def unpack_record_header(datagram: bytes) -> tuple[int, int, int, int, int]:
    content_type, version, epoch, sequence_high, sequence_low, length = struct.unpack(
        "!BHHIHH", datagram[:13]
    )
    return content_type, version, epoch, (sequence_high << 16) | sequence_low, length
