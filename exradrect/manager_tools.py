"""Local maintenance, sanitized event viewing and explicit release checks."""

from datetime import datetime
import http.client
import json
import re
import shutil
import socket
import ssl
import urllib.request

from . import __version__
from .store import private_file, safe_tree
from .profile_events import allowed_event

RELEASES = "https://github.com/Depmaster60/Exradrect/releases"
UPDATE_HOST = "api.github.com"
UPDATE_PATH = "/repos/Depmaster60/Exradrect/releases/latest"


def update_info(route, upstream=None):
    headers = {"User-Agent": "Extrad/" + __version__, "Accept": "application/vnd.github+json"}
    if route in ("direct", "system"):
        handler = urllib.request.ProxyHandler({}) if route == "direct" else urllib.request.ProxyHandler()
        with urllib.request.build_opener(handler).open(
            urllib.request.Request("https://" + UPDATE_HOST + UPDATE_PATH, headers=headers), timeout=8
        ) as response:
            raw = response.read(262145)
    else:
        from .proxy_relay import AuthProxyRelay
        from .proxy_check import ProxyInput, socks_tunnel

        if upstream is None:
            raise ValueError("Выбранный прокси менеджера недоступен.")
        relay = AuthProxyRelay(upstream)
        try:
            port = relay.endpoint["port"]
            with socket.create_connection(("127.0.0.1", port), timeout=10) as plain:
                socks_tunnel(plain, ProxyInput("socks5", "127.0.0.1", port), {}, UPDATE_HOST, 443)
                with ssl.create_default_context().wrap_socket(plain, server_hostname=UPDATE_HOST) as tls:
                    tls.sendall(
                        (
                            f"GET {UPDATE_PATH} HTTP/1.1\r\nHost: {UPDATE_HOST}\r\nUser-Agent: Extrad/{__version__}\r\nConnection: close\r\n\r\n"
                        ).encode()
                    )
                    with http.client.HTTPResponse(tls) as response:
                        response.begin()
                        if response.status != 200:
                            raise ValueError(f"GitHub HTTP {response.status}")
                        raw = response.read(262145)
        finally:
            relay.close()
    if len(raw) > 262144:
        raise ValueError("Слишком большой ответ GitHub.")
    tag = json.loads(raw).get("tag_name", "")
    if not re.fullmatch(r"v\d{1,4}\.\d{1,4}\.\d{1,4}", tag):
        raise ValueError("Некорректная версия в ответе GitHub.")
    return tag, tuple(map(int, tag[1:].split("."))) > tuple(map(int, __version__.split(".")))


def event_text(store):
    lines = []
    for suffix in (".3", ".2", ".1", ""):
        path = store.root / ("events.jsonl" + suffix)
        private_file(path)
        if not path.is_file():
            continue
        with path.open(encoding="utf-8", errors="replace") as stream:
            for line in stream:
                try:
                    record = json.loads(line)
                    event = record["event"]
                    pid = record["profile"]
                    if not allowed_event(event, pid):
                        continue
                    stamp = datetime.fromtimestamp(record["time"]).strftime("%Y-%m-%d %H:%M:%S")
                    lines.append(f"{stamp}  {event}  {pid}")
                except (KeyError, TypeError, ValueError, OSError, OverflowError):
                    continue
    return "\n".join(lines[-1000:])


def clear_caches(store, life):
    # Only documented expendable Chromium caches inside stopped Extrad profiles.
    from .platform_win import filesystem_path

    life.reconcile()
    removed = skipped = 0
    for row in store.list() + store.list(True):
        if row["state"] != "stopped":
            skipped += 1
            continue
        directory = store.path(row["id"])
        for rel in (
            "Default/Cache",
            "Default/Code Cache",
            "Default/GPUCache",
            "ShaderCache",
            "GrShaderCache",
            "GraphiteDawnCache",
        ):
            folder = directory / rel
            if folder.resolve() != folder or not folder.is_relative_to(store.root / "profiles"):
                raise ValueError("Небезопасный каталог кэша.")
            if folder.is_dir():
                safe_tree(folder)
                shutil.rmtree(filesystem_path(folder))
                removed += 1
    return removed, skipped
