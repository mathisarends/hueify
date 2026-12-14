import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, closing
from unittest.mock import MagicMock

import pytest

from hueify import EntertainmentAuthenticationError, EntertainmentError
from hueify.entertainment.dtls import (
    CIPHER_SUITE,
    ContentType,
    DtlsPskConnection,
    HandshakeType,
    _Datagrams,  # smelt: ignore[tests/private-access] -- Inject reordered packets without relying on UDP delivery order.
)
from hueify.entertainment.records import (
    HANDSHAKE_HEADER_LENGTH,
    RECORD_HEADER_LENGTH,
    parse_records,
)

from .bridge import (
    APP_KEY,
    CLIENT_KEY,
    CLOSE_NOTIFY,
    INTERNAL_ERROR,
    FakeBridge,
    handshake_message,
    record,
    unpack_record_header,
)

DTLS_1_2_ON_THE_WIRE = 0xFEFD
RANDOM_LENGTH = 32


class TestHandshakeOrdering:
    def make_connection(self) -> DtlsPskConnection:
        return DtlsPskConnection(
            MagicMock(), _Datagrams(), APP_KEY.encode(), bytes.fromhex(CLIENT_KEY)
        )

    def test_duplicate_datagrams_do_not_change_the_transcript(self) -> None:
        connection = self.make_connection()
        hello = handshake_message(HandshakeType.SERVER_HELLO, 0, b"hello")
        packet = record(ContentType.HANDSHAKE, 0, 0, hello)
        assert connection._read_handshake(packet)
        assert connection._read_handshake(packet) == {}
        assert connection._transcript == hello

    def test_messages_are_processed_in_sequence_across_datagrams(self) -> None:
        connection = self.make_connection()
        hello = handshake_message(HandshakeType.SERVER_HELLO, 0, b"hello")
        done = handshake_message(HandshakeType.SERVER_HELLO_DONE, 1, b"")
        assert (
            connection._read_handshake(record(ContentType.HANDSHAKE, 0, 1, done)) == {}
        )
        messages = connection._read_handshake(
            record(ContentType.HANDSHAKE, 0, 0, hello)
        )
        assert list(messages) == [
            HandshakeType.SERVER_HELLO,
            HandshakeType.SERVER_HELLO_DONE,
        ]
        assert connection._transcript == hello + done

    @pytest.mark.asyncio
    async def test_partial_server_flight_survives_a_retry(
        self, impatient_handshake: None
    ) -> None:
        connection = self.make_connection()
        connection._receive_message_seq = 1
        hello = handshake_message(
            HandshakeType.SERVER_HELLO, 1, b"\xfe\xfd" + bytes(32)
        )
        done = handshake_message(HandshakeType.SERVER_HELLO_DONE, 2, b"")
        packets = [hello, hello + done]

        def answer(_: bytes) -> None:
            connection._datagrams.datagram_received(
                record(ContentType.HANDSHAKE, 0, 0, packets.pop(0)), None
            )

        connection._transport.sendto.side_effect = answer
        await connection._exchange_hello(bytes(32), b"cookie")
        sent = connection._transport.sendto.call_args_list
        first = parse_records(sent[0].args[0])[0].fragment
        assert len(sent) == 2
        assert parse_records(sent[1].args[0])[0].fragment == first
        assert connection._transcript == first + hello + done

    def test_plaintext_finished_is_not_accepted(self) -> None:
        connection = self.make_connection()
        finished = handshake_message(HandshakeType.FINISHED, 0, b"unprotected")
        assert (
            connection._read_handshake(record(ContentType.HANDSHAKE, 0, 0, finished))
            == {}
        )
        assert connection._transcript == b""


async def first_client_hello() -> bytes:
    """The first datagram a connect attempt puts on the wire, against a deaf peer."""
    received: asyncio.Queue[bytes] = asyncio.Queue()

    class Deaf(asyncio.DatagramProtocol):
        def datagram_received(self, data: bytes, addr: object) -> None:
            received.put_nowait(data)

    loop = asyncio.get_running_loop()
    transport, _ = await loop.create_datagram_endpoint(
        Deaf, local_addr=("127.0.0.1", 0)
    )
    port = transport.get_extra_info("socket").getsockname()[1]
    connecting = asyncio.create_task(
        DtlsPskConnection.connect("127.0.0.1", APP_KEY, CLIENT_KEY, port=port)
    )
    try:
        return await asyncio.wait_for(received.get(), timeout=2)
    finally:
        connecting.cancel()
        await asyncio.gather(connecting, return_exceptions=True)
        transport.close()


class TestClientHelloOnTheWire:
    """Pins the bytes the bridge has to recognize, without a peer to parse them."""

    @pytest.mark.asyncio
    async def test_is_one_dtls_1_2_handshake_record(self) -> None:
        first_datagram = await first_client_hello()

        content_type, version, epoch, sequence, length = unpack_record_header(
            first_datagram
        )

        assert content_type == ContentType.HANDSHAKE
        assert version == DTLS_1_2_ON_THE_WIRE
        assert (epoch, sequence) == (0, 0)
        assert length == len(first_datagram) - RECORD_HEADER_LENGTH

    @pytest.mark.asyncio
    async def test_offers_only_the_suite_the_bridge_speaks(self) -> None:
        first_datagram = await first_client_hello()

        body = first_datagram[RECORD_HEADER_LENGTH + HANDSHAKE_HEADER_LENGTH :]
        cookie_length = body[2 + RANDOM_LENGTH + 1]
        suites_at = 2 + RANDOM_LENGTH + 2 + cookie_length

        assert body[:2] == b"\xfe\xfd"  # client version
        assert cookie_length == 0  # the first hello has no cookie yet
        assert body[suites_at : suites_at + 2] == b"\x00\x02"  # two bytes of suites
        assert body[suites_at + 2 : suites_at + 4] == CIPHER_SUITE
        assert body[suites_at + 4 :] == b"\x01\x00"  # one compression method: none

    @pytest.mark.asyncio
    async def test_the_handshake_starts_at_message_zero(self) -> None:
        first_datagram = await first_client_hello()

        message = first_datagram[RECORD_HEADER_LENGTH:]

        assert message[0] == HandshakeType.CLIENT_HELLO
        assert message[4:6] == b"\x00\x00"  # message_seq
        assert message[6:9] == b"\x00\x00\x00"  # fragment offset


@asynccontextmanager
async def connected(bridge: FakeBridge) -> AsyncIterator[DtlsPskConnection]:
    async with bridge.listen() as port:
        connection = await DtlsPskConnection.connect(
            "127.0.0.1", APP_KEY, CLIENT_KEY, port=port
        )
        with closing(connection):
            yield connection


async def wait_for_alert(connection: DtlsPskConnection) -> None:
    async with asyncio.timeout(1):
        while not connection.closed:
            await asyncio.sleep(0)


class TestHandshake:
    @pytest.mark.asyncio
    async def test_retries_a_lost_server_finished(
        self, impatient_handshake: None
    ) -> None:
        bridge = FakeBridge(finished_to_drop=1)
        async with asyncio.timeout(3), connected(bridge) as connection:
            connection.send(b"confirmed")
            assert await bridge.wait_for_frames(1) == [b"confirmed"]
            assert bridge.finished_sent == 2

    @pytest.mark.asyncio
    async def test_missing_server_finished_fails_after_bounded_retries(
        self, impatient_handshake: None
    ) -> None:
        bridge = FakeBridge(finished_to_drop=100)
        retried = MagicMock()
        async with bridge.listen() as port:
            async with asyncio.timeout(3):
                with pytest.raises(
                    EntertainmentError, match="Finished message after 3 attempts"
                ):
                    await DtlsPskConnection.connect(
                        "127.0.0.1", APP_KEY, CLIENT_KEY, port=port, on_retry=retried
                    )
            assert [call.args for call in retried.call_args_list] == [
                ("server_finished", 1, 2),
                ("server_finished", 2, 2),
            ]
            assert bridge.finished_sent == 3
            assert bridge.frames == []

    @pytest.mark.asyncio
    async def test_completes_against_a_bridge_and_carries_frames(self) -> None:
        bridge = FakeBridge()
        async with connected(bridge) as connection:
            connection.send(b"the-first-frame")
            frames = await bridge.wait_for_frames(1)

        assert bridge.client_finished_verified is True
        assert bridge.identity == APP_KEY.encode()
        assert frames == [b"the-first-frame"]
        assert connection.error is None

    @pytest.mark.asyncio
    async def test_sends_frames_in_order_and_unchanged(self) -> None:
        bridge = FakeBridge()
        async with connected(bridge) as connection:
            for index in range(5):
                connection.send(f"frame-{index}".encode())
            frames = await bridge.wait_for_frames(5)

        assert frames == [f"frame-{index}".encode() for index in range(5)]

    @pytest.mark.asyncio
    async def test_resends_a_hello_the_bridge_never_answered(
        self, impatient_handshake: None
    ) -> None:
        bridge = FakeBridge(hellos_to_drop=1)
        async with connected(bridge):
            assert bridge.client_finished_verified is True

    @pytest.mark.asyncio
    async def test_a_client_key_the_bridge_does_not_share_is_reported_as_such(
        self, impatient_handshake: None
    ) -> None:
        """A key left over from an earlier registration looks exactly like this.

        The bridge keeps one client key per application key, finds the identity,
        derives a session from the *other* key and cannot read the client's
        Finished - so the message has to name the pairing, not just the key.
        """
        bridge = FakeBridge(client_key="ff" * 16)
        async with bridge.listen() as port:
            with pytest.raises(EntertainmentAuthenticationError) as error:
                await DtlsPskConnection.connect(
                    "127.0.0.1", APP_KEY, CLIENT_KEY, port=port
                )

        assert "bad record mac" in str(error.value)
        assert "HUE_CLIENT_KEY" in str(error.value)
        assert "HUE_APP_KEY" in str(error.value)

    @pytest.mark.asyncio
    async def test_a_silent_bridge_names_the_likely_reason(
        self, impatient_handshake: None
    ) -> None:
        loop = asyncio.get_running_loop()
        transport, _ = await loop.create_datagram_endpoint(
            asyncio.DatagramProtocol, local_addr=("127.0.0.1", 0)
        )
        port = transport.get_extra_info("socket").getsockname()[1]
        with (
            closing(transport),
            pytest.raises(EntertainmentError, match="Streaming has to be started"),
        ):
            await DtlsPskConnection.connect("127.0.0.1", APP_KEY, CLIENT_KEY, port=port)

    @pytest.mark.asyncio
    async def test_a_client_key_that_is_not_hexadecimal_is_refused(self) -> None:
        with pytest.raises(EntertainmentError, match="hexadecimal"):
            await DtlsPskConnection.connect(
                "127.0.0.1", APP_KEY, "not-a-key", port=2100
            )

    @pytest.mark.asyncio
    async def test_a_port_nobody_listens_on_fails_without_retrying_forever(
        self, impatient_handshake: None
    ) -> None:
        with pytest.raises(EntertainmentError):
            await DtlsPskConnection.connect("127.0.0.1", APP_KEY, CLIENT_KEY, port=1)


class TestAfterTheHandshake:
    @pytest.mark.asyncio
    async def test_an_alert_from_the_bridge_ends_the_connection(self) -> None:
        bridge = FakeBridge(alert_after_handshake=INTERNAL_ERROR)
        async with connected(bridge) as connection:
            await wait_for_alert(connection)

        assert isinstance(connection.error, EntertainmentError)
        assert "internal error" in str(connection.error)
        assert connection.closed

        with pytest.raises(EntertainmentError, match="internal error"):
            connection.send(b"frame")

    @pytest.mark.asyncio
    async def test_a_closed_connection_refuses_to_send(self) -> None:
        bridge = FakeBridge()
        async with connected(bridge) as connection:
            connection.close()

            with pytest.raises(EntertainmentError, match="closed"):
                connection.send(b"frame")

    @pytest.mark.asyncio
    async def test_closing_twice_is_harmless(self) -> None:
        bridge = FakeBridge()
        async with connected(bridge) as connection:
            connection.close()
            connection.close()
            assert connection.closed
            assert connection.error is None

    @pytest.mark.asyncio
    async def test_a_close_notify_is_not_read_as_a_rejected_key(self) -> None:
        bridge = FakeBridge(alert_after_handshake=CLOSE_NOTIFY)
        async with connected(bridge) as connection:
            await wait_for_alert(connection)

        assert isinstance(connection.error, EntertainmentError)
        assert not isinstance(connection.error, EntertainmentAuthenticationError)
        assert "close notify" in str(connection.error)


class TestFakeBridgeIsNotFoolingItself:
    """The peer has to be a peer: unreadable records make it complain."""

    @pytest.mark.asyncio
    async def test_it_notices_records_it_cannot_decrypt(self) -> None:
        bridge = FakeBridge()
        async with connected(bridge) as connection:
            # Bypass send() to deliver a record with an invalid authentication tag.
            connection._transport.sendto(
                record(ContentType.APPLICATION_DATA, 1, 1, bytes(32))
            )
            await wait_for_alert(connection)
            assert isinstance(connection.error, EntertainmentAuthenticationError)
            assert "bad record mac" in str(connection.error)
            assert bridge.frames == []
