"""DNS packet checks and real loopback DNS, TLS and SOCKS routes."""

from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import os
import shutil
import socket
import socketserver
import struct
import tempfile
import threading
import unittest
from unittest.mock import patch

from exradrect.profile_resolver import Resolver, addresses, encoded_name, read_name, server_url
from exradrect.proxy_check import ProxyFailure, ProxyInput, exact, socks_tunnel
from exradrect.proxy_relay import AuthProxyRelay
from tests import test_proxy_auth as fixtures


def reply(query):
    name, pos = read_name(query, 12)
    (qtype,) = struct.unpack_from("!H", query, pos)
    ipv6 = name == "v6.invalid"
    address = None if ipv6 and qtype == 1 else "::1" if ipv6 else "127.0.0.1"
    data = ipaddress.ip_address(address).packed if address else b""
    answer = b"\xc0\x0c" + struct.pack("!HHIH", qtype, 1, 60, len(data)) + data if data else b""
    return query[:2] + struct.pack("!5H", 0x8180, 1, bool(data), 0, 0) + query[12:] + answer


class DNSFixture(socketserver.BaseRequestHandler):
    def handle(self):
        query = exact(self.request, int.from_bytes(exact(self.request, 2), "big"))
        self.server.questions.append(read_name(query, 12)[0])
        result = reply(query)
        self.request.sendall(struct.pack("!H", len(result)) + result)


class DoHFixture(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        if self.path != "/dns-query" or self.headers.get_content_type() != "application/dns-message":
            self.send_error(400)
            return
        data = reply(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(200)
        self.send_header("Content-Type", "application/dns-message")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class ResolverTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)

    def server(self, handler, cls=fixtures.Server, tls=None):
        server = self.stack.enter_context(cls(("127.0.0.1", 0), handler))
        server.questions = []
        if tls:
            server.socket = tls.wrap_socket(server.socket, server_side=True)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.stack.callback(server.shutdown)
        return server

    def test_urls_names_and_responses(self):
        self.assertEqual(server_url("::1"), "tls://[::1]")
        for value in (
            "https://dns.test/ with-space",
            "file:///localhost",
            "tls://a/path",
            "https://a:0",
            "tcp://u:p@a",
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                server_url(value)
        wire = (
            struct.pack("!6H", 123, 0x100, 1, 0, 0, 0)
            + encoded_name("test.invalid")
            + struct.pack("!HH", 1, 1)
        )
        self.assertEqual(addresses(reply(wire), 123, "test.invalid", 1), ("127.0.0.1", 60))
        for data in (reply(wire)[:-2], b"", reply(wire)[:12] + b"\xc0\x0c"):
            with self.assertRaises(ValueError):
                addresses(data, 123, "test.invalid", 1)
        with self.assertRaises(ValueError):
            addresses(reply(wire), 456, "test.invalid", 1)
        with self.assertRaises(ValueError):
            addresses(reply(wire), 123, "other.invalid", 1)

    def test_ipv4_ipv6_cache_and_closed_upstream(self):
        dns = self.server(DNSFixture)
        url = "tcp://127.0.0.1:" + str(dns.server_address[1])
        resolver = Resolver(url)
        self.assertEqual(resolver.resolve("abc.invalid"), "127.0.0.1")
        self.assertEqual(resolver.resolve("ABC.invalid."), "127.0.0.1")
        self.assertEqual(resolver.resolve("v6.invalid"), "::1")
        self.assertEqual(dns.questions, ["abc.invalid", "v6.invalid", "v6.invalid"])
        with self.assertRaises(ProxyFailure):
            resolver.resolve("v6.invalid", ipv4_only=True)
        with socket.socket() as unavailable:
            unavailable.bind(("127.0.0.1", 0))
            isolated = Resolver(url, ProxyInput("http", "127.0.0.1", unavailable.getsockname()[1]))
            self.stack.callback(isolated.close)
            with self.assertRaises(ProxyFailure):
                isolated.resolve("closed.invalid")
        self.assertNotIn("closed.invalid", dns.questions)

    def test_dns_goes_through_assigned_upstream(self):
        dns = self.server(DNSFixture)
        fixture = fixtures.AuthRelayTests()
        fixture.setUp()
        self.stack.callback(fixture.tearDown)
        fixture.origin = dns
        port = fixture.upstream("http", require_auth=False).server_address[1]
        resolver = Resolver("tcp://resolver.invalid:53", ProxyInput("http", "127.0.0.1", port))
        self.stack.callback(resolver.close)
        self.assertEqual(resolver.resolve("routed.invalid"), "127.0.0.1")
        self.assertIn(b"CONNECT resolver.invalid:53 HTTP/1.1", fixture.destinations)
        self.assertEqual(dns.questions, ["routed.invalid"])

    def test_tls_and_https_verify_certificates(self):
        pwsh = shutil.which("pwsh")
        if not pwsh:
            self.skipTest("PowerShell 7 required for temporary TLS certificate")
        folder = self.stack.enter_context(tempfile.TemporaryDirectory())
        cert, tls = fixtures.fixture_certificate(folder, pwsh)
        for scheme, handler, cls in [
            ("tls", DNSFixture, fixtures.Server),
            ("https", DoHFixture, ThreadingHTTPServer),
        ]:
            with self.subTest(scheme=scheme):
                port = self.server(handler, cls, tls).server_address[1]
                address = f"{scheme}://localhost:{port}"
                with self.assertRaises(ProxyFailure):
                    Resolver(address).resolve("untrusted.invalid")
                with patch.dict(os.environ, SSL_CERT_FILE=str(cert)):
                    self.assertEqual(Resolver(address).resolve("verified.invalid"), "127.0.0.1")
                    with self.assertRaises(ProxyFailure):
                        Resolver(f"{scheme}://127.0.0.1:{port}").resolve("mismatch.invalid")

    def test_relay_enforces_subdomains_before_resolution(self):
        dns = self.server(DNSFixture)

        class Echo(socketserver.BaseRequestHandler):
            def handle(self):
                self.server.questions.append("received")
                self.request.sendall(exact(self.request, 4))

        origin = self.server(Echo)
        relay = AuthProxyRelay(
            None,
            profile="fixture",
            blocked=("blocked.invalid",),
            dns="tcp://127.0.0.1:" + str(dns.server_address[1]),
        )
        self.stack.callback(relay.close)
        proxy = ProxyInput("socks5", "127.0.0.1", relay.endpoint["port"])
        for host in ("blocked.invalid", "sub.blocked.invalid", "allowed.invalid"):
            with socket.create_connection((proxy.host, proxy.port), timeout=2) as connection:
                if "blocked" in host:
                    with self.assertRaises(ProxyFailure):
                        socks_tunnel(connection, proxy, {}, host, origin.server_address[1])
                else:
                    socks_tunnel(connection, proxy, {}, host, origin.server_address[1])
                    connection.sendall(b"PASS")
                    self.assertEqual(exact(connection, 4), b"PASS")
        self.assertEqual(dns.questions, ["allowed.invalid"])
        self.assertEqual(origin.questions, ["received"])
