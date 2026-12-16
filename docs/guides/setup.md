# Setup

Hueify needs the IP address of your bridge and an application key.

## Get your keys

Run the interactive setup and press the bridge's link button when prompted:

```python
from hueify.onboarding import setup

credentials = setup()
```

It prints the values Hueify reads from your environment or a `.env` file:

| Variable | Needed for |
| --- | --- |
| `HUE_BRIDGE_IP` | Everything |
| `HUE_APP_KEY` | Everything |
| `HUE_CLIENT_KEY` | [Entertainment streaming](entertainment.md) only |

The bridge shows the client key once, so save it even if you don't need it yet.
The keys control your bridge; keep them out of version control.

To build your own onboarding, call the steps yourself:

```python
from hueify.onboarding import discover_bridges, register_app_key

bridges = await discover_bridges()
app = await register_app_key(bridges[0].internalipaddress)
app.app_key, app.client_key
```

`discover_bridges()` asks the Philips service at `discovery.meethue.com` for the
bridges on your network. If you already know the IP address, skip it.

## Pass credentials in code

Constructor arguments win over the environment:

```python
from hueify import Hue

hue = Hue(bridge_ip="192.168.1.10", app_key="…")
```

If something is missing, `Hue()` raises `MissingCredentialsError` and explains
how to fix it.

## Open and close the client

`Hue` owns one HTTP client. Use it as an async context manager or call
`await hue.close()` yourself. Entering the context does not contact the bridge yet.

## Timeouts, TLS and transport

```python
async with Hue(timeout=5.0, verify_ssl=True) as hue:
    lights = await hue.lights.list()
```

| Argument | Default | Meaning |
| --- | --- | --- |
| `timeout` | `10` seconds | REST timeout. Also accepts `httpx2.Timeout` or `None`. |
| `verify_ssl` | `False` | Certificate checks for REST requests and the event stream, including reconnects. With a custom transport, configure TLS on the transport itself. |
| `transport` | `None` | An `httpx2.AsyncBaseTransport` for custom networking, or `httpx2.MockTransport` for tests. It carries REST requests and the event stream at `/eventstream/clip/v2`. Closing the client closes it. |
| `reconnect` | `ReconnectPolicy()` | Timing and limits for [event stream reconnects](events.md#reconnects). |
| `event_queue_size` | `256` | How many unread events [each watch buffers](events.md#order-and-backpressure). |

Certificate checks are off by default because bridges can use self-signed
certificates. Pass `True` to verify against the operating system's trust store,
or an `ssl.SSLContext` that contains the bridge's CA.

When the bridge negotiates HTTP/2, REST requests can reuse the event stream's
open connection. This avoids a new TLS handshake for commands sent after REST
traffic has been idle. A connection error or network read timeout can interrupt
both the event stream and REST requests in flight. Bridges that negotiate
HTTP/1.1 use separate connections for the open event stream and REST requests.
