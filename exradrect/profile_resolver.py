"""Optional DNS over HTTPS/TLS/TCP using the profile's selected upstream."""

from contextlib import ExitStack
import http.client
import ipaddress
import secrets
import socket
import ssl
import struct
import threading
import time
from urllib.parse import urlsplit

from .manager_settings import domain_name
from .proxy_check import ProxyFailure, ProxyInput, exact, socks_tunnel


def server_url(value):
    if (
        not isinstance(value, str)
        or len(value) > 2048
        or any(ord(c) < 33 or ord(c) > 126 or c in '"\\' for c in value)
    ):
        raise ValueError("Некорректный адрес DNS-сервера.")
    if not value:
        return ""
    if "://" not in value:
        try:
            address = ipaddress.ip_address(value)
        except ValueError:
            raise ValueError("Укажите HTTPS, tls:// или tcp:// в адресе DNS.") from None
        value = "tls://" + (f"[{address}]" if address.version == 6 else str(address))
    parts = urlsplit(value)
    if (
        parts.scheme not in ("https", "tls", "tcp")
        or not parts.hostname
        or parts.username is not None
        or parts.password is not None
        or parts.query
        or parts.fragment
        or (parts.scheme != "https" and parts.path not in ("", "/"))
        or parts.port == 0
    ):
        raise ValueError("Некорректный адрес DNS-сервера.")
    domain_name(parts.hostname)
    return value


def encoded_name(name):
    return b"".join(bytes([len(label)]) + label.encode("ascii") for label in name.split(".")) + b"\0"


def read_name(data, pos):
    parts = []
    seen = set()
    end = None
    size = 0
    while pos < len(data) and pos not in seen and len(seen) < 128:
        seen.add(pos)
        n = data[pos]
        pos += 1
        if n == 0:
            return ".".join(parts).lower(), pos if end is None else end
        if n & 0xC0 == 0xC0:
            if pos >= len(data):
                break
            if end is None:
                end = pos + 1
            pos = ((n & 63) << 8) | data[pos]
            continue
        if n > 63 or pos + n > len(data) or size + n + 1 > 255:
            break
        parts.append(data[pos : pos + n].decode("ascii"))
        size += n + 1
        pos += n
    raise ValueError("Некорректное имя в ответе DNS.")


def addresses(msg, query_id, name, qtype):
    if len(msg) < 12:
        raise ValueError("Неполный ответ DNS.")
    tx, flags, questions, count, _, _ = struct.unpack_from("!6H", msg)
    if tx != query_id or not flags & 0x8000 or flags & 0x7A0F or questions != 1:
        raise ValueError("DNS-сервер отклонил запрос.")
    qname, pos = read_name(msg, 12)
    if qname != name or msg[pos : pos + 4] != struct.pack("!HH", qtype, 1):
        raise ValueError("Ответ DNS относится к другому имени.")
    pos += 4
    aliases = {}
    results = {}
    for _ in range(count):
        owner, pos = read_name(msg, pos)
        if pos + 10 > len(msg):
            raise ValueError("Неполный ответ DNS.")
        typ, cl, ttl, size = struct.unpack_from("!HHIH", msg, pos)
        pos += 10
        if pos + size > len(msg):
            raise ValueError("Неполный ответ DNS.")
        if cl == 1 and typ == 5:
            alias, end = read_name(msg, pos)
            if end != pos + size:
                raise ValueError("Некорректный CNAME.")
            aliases[owner] = (alias, ttl)
        if cl == 1 and typ == qtype and size == (4 if qtype == 1 else 16):
            results.setdefault(owner, []).append((str(ipaddress.ip_address(msg[pos : pos + size])), ttl))
        pos += size
    ttl = 300
    for _ in range(16):
        if name in results:
            ip, valid = results[name][0]
            return ip, min(ttl, valid)
        if name not in aliases:
            return None
        name, valid = aliases[name]
        ttl = min(ttl, valid)
    raise ValueError("Цепочка CNAME слишком длинная.")


class Resolver:
    def __init__(self, url, upstream=None):
        self.url = urlsplit(server_url(url))
        self.cache = {}
        self.lock = threading.Lock()
        self.relay = None
        if upstream:
            from .proxy_relay import AuthProxyRelay

            self.relay = AuthProxyRelay(upstream)

    def query(self, wire):
        host = self.url.hostname
        port = self.url.port or {"https": 443, "tls": 853, "tcp": 53}[self.url.scheme]
        with ExitStack() as stack:
            if self.relay:
                local = self.relay.endpoint["port"]
                stream = stack.enter_context(socket.create_connection(("127.0.0.1", local), timeout=6))
                socks_tunnel(stream, ProxyInput("socks5", "127.0.0.1", local), {}, host, port)
            else:
                stream = stack.enter_context(socket.create_connection((host, port), timeout=6))
            if self.url.scheme != "tcp":
                stream = stack.enter_context(
                    ssl.create_default_context().wrap_socket(stream, server_hostname=host)
                )
            if self.url.scheme == "https":
                path = self.url.path or "/dns-query"
                headers = (
                    f"POST {path} HTTP/1.1\r\nHost: {self.url.netloc}\r\nContent-Type: application/dns-message\r\n"
                    f"Accept: application/dns-message\r\nContent-Length: {len(wire)}\r\nConnection: close\r\n\r\n"
                )
                stream.sendall(headers.encode("ascii") + wire)
                with http.client.HTTPResponse(stream) as response:
                    response.begin()
                    if (
                        response.status != 200
                        or response.headers.get_content_type() != "application/dns-message"
                    ):
                        raise ProxyFailure("resolver_rejected")
                    data = response.read(65536)
                    if len(data) > 65535:
                        raise ProxyFailure("resolver_rejected")
                    return data
            stream.sendall(struct.pack("!H", len(wire)) + wire)
            return exact(stream, int.from_bytes(exact(stream, 2), "big"))

    def resolve(self, host, *, ipv4_only=False):
        try:
            return str(ipaddress.ip_address(host))
        except ValueError:
            pass
        name = domain_name(host)
        key = (name, ipv4_only)
        with self.lock:
            cached = self.cache.get(key)
            if cached and cached[1] > time.monotonic():
                return cached[0]
        try:
            for typ in (1,) if ipv4_only else (1, 28):
                tx = secrets.randbits(16)
                wire = (
                    struct.pack("!6H", tx, 0x100, 1, 0, 0, 0)
                    + encoded_name(name)
                    + struct.pack("!HH", typ, 1)
                )
                result = addresses(self.query(wire), tx, name, typ)
                if result:
                    address, ttl = result
                    with self.lock:
                        if len(self.cache) >= 2048:
                            self.cache.pop(next(iter(self.cache)))
                        self.cache[key] = (address, time.monotonic() + ttl)
                    return address
        except (OSError, ValueError, ProxyFailure, http.client.HTTPException) as exc:
            raise ProxyFailure("resolver_failed") from exc
        raise ProxyFailure("resolver_failed")

    def close(self):
        if self.relay:
            self.relay.close()
