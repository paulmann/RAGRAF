"""Минимальный HTTP/3-клиент для проверки одного адреса.

Печатает: протокол, код ответа, размер тела, первый байт тела.
Нужен, чтобы отличать поведение сайта по HTTP/3 от HTTP/1.1.
"""
import argparse
import asyncio
import ssl
import sys

from aioquic.asyncio.client import connect
from aioquic.h3.connection import H3_ALPN, H3Connection
from aioquic.h3.events import DataReceived, HeadersReceived
from aioquic.quic.configuration import QuicConfiguration
from aioquic.quic.events import ProtocolNegotiated
from aioquic.quic.logger import QuicFileLogger
from aioquic.asyncio.protocol import QuicConnectionProtocol


class H3Get(QuicConnectionProtocol):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.http = H3Connection(self._quic)
        self.done = asyncio.get_event_loop().create_future()
        self.status = None
        self.body = b""
        self.alpn = None

    def quic_event_received(self, event):
        if isinstance(event, ProtocolNegotiated):
            self.alpn = event.alpn_protocol
        for h3_event in self.http.handle_event(event):
            if isinstance(h3_event, HeadersReceived):
                for name, value in h3_event.headers:
                    if name == b":status":
                        self.status = int(value)
            elif isinstance(h3_event, DataReceived):
                self.body += h3_event.data
                if h3_event.stream_ended and not self.done.done():
                    self.done.set_result(True)

    async def get(self, authority, path):
        stream_id = self._quic.get_next_available_stream_id()
        self.http.send_headers(
            stream_id,
            [
                (b":method", b"GET"),
                (b":scheme", b"https"),
                (b":authority", authority.encode()),
                (b":path", path.encode()),
                (b"user-agent", b"aioquic-h3check/1.0"),
                (b"accept", b"*/*"),
            ],
            end_stream=True,
        )
        await asyncio.wait_for(self.done, timeout=20)


async def run(host, path, insecure, port):
    config = QuicConfiguration(is_client=True, alpn_protocols=H3_ALPN)
    if insecure:
        config.verify_mode = ssl.CERT_NONE
    async with connect(
        host, port, configuration=config, create_protocol=H3Get, wait_connected=True
    ) as client:
        await client.get(host, path)
        body = client.body
        head = body[:120].decode("utf-8", "replace").replace("\n", " ")
        alpn = client.alpn
        if isinstance(alpn, bytes):
            alpn = alpn.decode()
        print(
            "alpn=%s status=%s bytes=%d head=%r"
            % (alpn, client.status, len(body), head)
        )
        return 0 if client.status == 200 else 1


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    parser.add_argument("--insecure", action="store_true")
    parser.add_argument("--port", type=int, default=443)
    args = parser.parse_args()
    url = args.url
    if not url.startswith("https://"):
        print("нужен https://")
        return 2
    rest = url[len("https://"):]
    host, _, path = rest.partition("/")
    path = "/" + path if path else "/"
    try:
        return asyncio.run(run(host, path, args.insecure, args.port))
    except Exception as exc:  # noqa: BLE001
        print("h3 ошибка: %s: %s" % (type(exc).__name__, exc))
        return 3


if __name__ == "__main__":
    sys.exit(main())
