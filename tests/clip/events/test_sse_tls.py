import asyncio
import ssl
from collections.abc import AsyncIterator
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from ipaddress import IPv4Address
from pathlib import Path

import h2.config
import h2.connection
import h2.events
import httpx2
import pytest
import pytest_asyncio

from hueify import Hue, ReconnectPolicy
from hueify.clip import ClipClient
from hueify.credentials import HueBridgeCredentials

BRIDGE_IP = "127.0.0.1"
APP_KEY = "a" * 40


@pytest.fixture
def bridge_tls(tmp_path: Path) -> tuple[ssl.SSLContext, ssl.SSLContext]:
    x509 = pytest.importorskip("cryptography.x509")
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, BRIDGE_IP)])
    now = datetime.now(
        UTC
    )  # smelt: ignore[tests/nondeterministic-data] -- TLS uses system time.
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(IPv4Address(BRIDGE_IP))]),
            critical=False,
        )
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    cert_path = tmp_path / "cert.pem"
    cert_path.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    key_path = tmp_path / "key.pem"
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    server_tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_tls.load_cert_chain(cert_path, key_path)
    client_tls = ssl.create_default_context(cafile=str(cert_path))
    return server_tls, client_tls


@pytest_asyncio.fixture
async def tls_bridge(
    bridge_tls: tuple[ssl.SSLContext, ssl.SSLContext], monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[str, ssl.SSLContext, asyncio.Queue[bytes]]]:
    server_tls, client_tls = bridge_tls
    requests: asyncio.Queue[bytes] = asyncio.Queue()

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            requests.put_nowait(await reader.readuntil(b"\r\n\r\n"))
            writer.write(
                b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\n"
                b"Connection: close\r\nContent-Length: 0\r\n\r\n"
            )
            await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()
            with suppress(ConnectionError):
                await writer.wait_closed()

    monkeypatch.setenv("NO_PROXY", BRIDGE_IP)
    server = await asyncio.start_server(serve, BRIDGE_IP, 0, ssl=server_tls)
    async with server:
        port = server.sockets[0].getsockname()[1]
        yield f"https://{BRIDGE_IP}:{port}/eventstream/clip/v2", client_tls, requests


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "trust_bridge",
    [True, False],
    ids=["trusted-context", "verification-disabled"],
)
async def test_sse_connects_and_reconnects_over_tls(
    tls_bridge, monkeypatch: pytest.MonkeyPatch, trust_bridge: bool
) -> None:
    url, client_tls, requests = tls_bridge
    policy = ReconnectPolicy(initial_backoff=0.01, max_backoff=0.01)
    verify_ssl = client_tls if trust_bridge else False
    async with Hue(
        bridge_ip=BRIDGE_IP,
        app_key=APP_KEY,
        reconnect=policy,
        verify_ssl=verify_ssl,
    ) as hue:
        monkeypatch.setattr(hue.events._stream, "_url", url)
        await hue.events.start(timeout_seconds=2)
        async with asyncio.timeout(2):
            for _ in range(2):
                request = await requests.get()
                assert request.startswith(b"GET /eventstream/clip/v2 ")
                assert f"hue-application-key: {APP_KEY}".encode() in request.lower()


@pytest.mark.asyncio
async def test_sse_rejects_an_untrusted_bridge_certificate(
    tls_bridge, monkeypatch: pytest.MonkeyPatch
) -> None:
    url, _, requests = tls_bridge
    async with Hue(bridge_ip=BRIDGE_IP, app_key=APP_KEY, verify_ssl=True) as hue:
        monkeypatch.setattr(hue.events._stream, "_url", url)
        with pytest.raises(httpx2.ConnectError) as caught:
            await hue.events.start(timeout_seconds=0.5)

        # The wording comes from the operating system's trust store, so only
        # the kind of failure is portable.
        assert _caused_by(caught.value, ssl.SSLCertVerificationError)

        assert not hue.events.connected
        assert requests.empty()


@pytest.mark.asyncio
async def test_rest_stays_in_flight_on_the_same_http2_connection_during_sse_reconnect(
    bridge_tls: tuple[ssl.SSLContext, ssl.SSLContext], monkeypatch: pytest.MonkeyPatch
) -> None:
    server_tls, client_tls = bridge_tls
    server_tls.set_alpn_protocols(["h2"])
    requests: list[tuple[int, str]] = []

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        connection = h2.connection.H2Connection(
            h2.config.H2Configuration(client_side=False, header_encoding="utf-8")
        )
        connection.initiate_connection()
        writer.write(connection.data_to_send())
        event_stream = None
        rest_stream = None
        try:
            while data := await reader.read(65536):
                for event in connection.receive_data(data):
                    if not isinstance(event, h2.events.RequestReceived):
                        continue
                    path = dict(event.headers)[":path"]
                    requests.append((event.stream_id, path))
                    if path == "/eventstream/clip/v2":
                        event_stream = event.stream_id
                        connection.send_headers(
                            event_stream,
                            [(":status", "200"), ("content-type", "text/event-stream")],
                        )
                        if rest_stream is not None:
                            connection.send_headers(rest_stream, [(":status", "200")])
                            connection.send_data(
                                rest_stream, b'{"data":[]}', end_stream=True
                            )
                    elif event_stream is not None:
                        rest_stream = event.stream_id
                        connection.end_stream(event_stream)
                writer.write(connection.data_to_send())
                await writer.drain()
        finally:
            writer.close()
            with suppress(ConnectionError):
                await writer.wait_closed()

    monkeypatch.setenv("NO_PROXY", BRIDGE_IP)
    server = await asyncio.start_server(serve, BRIDGE_IP, 0, ssl=server_tls)
    async with server:
        port = server.sockets[0].getsockname()[1]
        credentials = HueBridgeCredentials(HUE_BRIDGE_IP=BRIDGE_IP, HUE_APP_KEY=APP_KEY)
        credentials.hue_bridge_ip = f"{BRIDGE_IP}:{port}"
        policy = ReconnectPolicy(initial_backoff=0.01, max_backoff=0.01)
        async with ClipClient(
            credentials, reconnect=policy, verify_ssl=client_tls
        ) as clip:
            async with asyncio.timeout(2):
                await clip.events.start(timeout_seconds=2)
                assert await clip.raw.get("light") == {"data": []}

    assert requests == [
        (1, "/eventstream/clip/v2"),
        (3, "/clip/v2/resource/light"),
        (5, "/eventstream/clip/v2"),
    ]


def _caused_by(error: BaseException | None, kind: type[BaseException]) -> bool:
    while error is not None:
        if isinstance(error, kind):
            return True
        error = error.__cause__ or error.__context__
    return False
