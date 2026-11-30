"""Loopback integration API. Profile mutations run on the manager's Tk thread."""

from dataclasses import dataclass, field
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import queue
import re
import secrets
import threading
import time

from .archives import atomic_write
from .platform_win import protect, unprotect


def api_token(root, *, rotate=False):
    path = root / "integration-token.dpapi"
    if path.is_symlink() or path.is_junction():
        raise ValueError("Повреждён локальный ключ API.")
    if not rotate and path.exists():
        if not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError("Повреждён локальный ключ API.")
        with path.open("rb") as stream:
            ciphertext = stream.read(65537)
        if not 0 < len(ciphertext) <= 65536:
            raise ValueError("Повреждён локальный ключ API.")
        value = unprotect(ciphertext)
        if not re.fullmatch(rb"[A-Za-z0-9_-]{43}", value):
            raise ValueError("Повреждён локальный ключ API.")
        return value.decode("ascii")
    value = secrets.token_urlsafe(32)
    atomic_write(path, protect(value.encode("ascii")))
    return value


@dataclass
class Request:
    method: str
    path: str
    data: dict
    authorization: object = field(repr=False)
    expires: float = field(default_factory=lambda: time.monotonic() + 10)
    event: threading.Event = field(default_factory=threading.Event)
    answer: tuple = (503, {"error": "manager_closed"})


class LocalAPI:
    @property
    def token(self):
        return self._credential[0]

    @token.setter
    def token(self, value):
        # Capture the key and its generation together when authenticating a request.
        self._credential = (value, object())

    def __init__(self, app, port):
        self.app = app
        self.requests = queue.Queue(maxsize=32)
        self.closed = threading.Event()
        self.token = api_token(app.store.root)
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def setup(self):
                super().setup()
                self.connection.settimeout(5)

            def reply(self, status, value):
                raw = json.dumps(value, ensure_ascii=False).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def process(self):
                allowed_hosts = (
                    [f"127.0.0.1:{self.server.server_port}"],
                    [f"localhost:{self.server.server_port}"],
                )
                if (
                    self.headers.get_all("Origin")
                    or self.headers.get_all("Host") not in allowed_hosts
                    or self.headers.get_all("Transfer-Encoding")
                ):
                    return self.reply(403, {"error": "origin_denied"})
                auth = self.headers.get_all("Authorization", [])
                token, generation = owner._credential
                if len(auth) != 1 or not hmac.compare_digest(
                    auth[0].encode(), b"Bearer " + token.encode()
                ):
                    return self.reply(401, {"error": "invalid_token"})
                if self.path not in ("/v1/status", "/v1/profiles", "/v1/groups"):
                    return self.reply(404, {"error": "unknown_endpoint"})
                body = {}
                if self.command == "POST":
                    if self.path != "/v1/profiles":
                        return self.reply(405, {"error": "unsupported_method"})
                    try:
                        lengths = self.headers.get_all("Content-Length", [])
                        if len(lengths) != 1:
                            return self.reply(411, {"error": "content_length_required"})
                        length = int(lengths[0])
                        if not 0 < length <= 16384:
                            return self.reply(413, {"error": "invalid_size"})
                        if self.headers.get_content_type() != "application/json":
                            return self.reply(415, {"error": "expected_json"})
                        body = json.loads(self.rfile.read(length))
                    except (ValueError, UnicodeError):
                        return self.reply(400, {"error": "invalid_json"})
                req = Request(self.command, self.path, body, generation)
                try:
                    owner.requests.put_nowait(req)
                except queue.Full:
                    return self.reply(503, {"error": "busy"})
                while not req.event.wait(0.25):
                    if owner.closed.is_set():
                        return self.reply(503, {"error": "manager_closed"})
                    if time.monotonic() >= req.expires:
                        return self.reply(503, {"error": "busy"})
                return self.reply(*req.answer)

            do_GET = process
            do_POST = process

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.port = self.server.server_port
        self.thread = threading.Thread(
            target=self.server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True, name="local-api"
        )
        self.thread.start()
        self.timer = app.root.after(100, self.drain)

    def handle(self, req):
        app = self.app
        if req.method == "POST":
            from .proxy_settings import new_environment

            allowed = {"name", "folder", "description", "tags", "label"}
            if not isinstance(req.data, dict) or set(req.data) - allowed or not req.data.get("name"):
                return 400, {"error": "expected_profile_metadata"}
            cfg = {**req.data, "environment": new_environment(browser=app.life.browser, randomize=True)}
            (pid,) = app.store.create_many([cfg])
            app.refresh()
            return 201, {"id": pid}
        if req.path == "/v1/status":
            from . import __version__

            return 200, {"version": __version__, "profiles": len(app.store.list())}
        items = []
        for record in app.store.list():
            config = json.loads(record["config"])
            items.append(
                {
                    **{k: config[k] for k in ("name", "folder", "tags", "label")},
                    "id": record["id"],
                    "state": record["state"],
                }
            )
        if req.path == "/v1/groups":
            names = {v[0] for v in app.store.db.execute("SELECT name FROM workspace_folders")}
            return 200, {"groups": sorted(names | {p["folder"] for p in items if p["folder"]})}
        return 200, {"profiles": items}

    def drain(self):
        for _ in range(8):
            try:
                req = self.requests.get_nowait()
            except queue.Empty:
                break
            try:
                if req.authorization is not self._credential[1]:
                    req.answer = (401, {"error": "invalid_token"})
                elif time.monotonic() < req.expires:
                    req.answer = self.handle(req)
                else:
                    req.answer = (503, {"error": "busy"})
            except (ValueError, TypeError):
                req.answer = (400, {"error": "invalid_profile"})
            except Exception:
                req.answer = (500, {"error": "manager_operation_failed"})
            finally:
                req.event.set()
        if not self.closed.is_set():
            self.timer = self.app.root.after(100, self.drain)

    def close(self):
        self.closed.set()
        self.app.root.after_cancel(self.timer)
        self.server.shutdown()
        self.server.server_close()
