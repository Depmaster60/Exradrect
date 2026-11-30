"""Public loopback endpoints, staged settings and update source selection."""

from contextlib import closing
from dataclasses import replace
import http.client
import io
import json
import socket
import subprocess
import sys
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from exradrect.appearance import Appearance
from exradrect.local_api import LocalAPI, api_token
from exradrect.manager_runtime import ManagerRuntime
from exradrect.manager_settings import ManagerSettings
from exradrect.manager_tools import update_info
from exradrect.store import Store
from exradrect.team_client import TeamClient
from exradrect.team_server import ManagedServer
from exradrect.team_store import TeamStore


class Integrations(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(tmp.name)
        self.addCleanup(self.store.close)
        self.app = SimpleNamespace(
            root=MagicMock(),
            store=self.store,
            life=SimpleNamespace(browser=""),
            refresh=lambda: None,
            appearance_path=self.store.root / "appearance.json",
        )

    def request(self, api, path, *, method="GET", data=None, headers=None):
        result = []

        def work():
            try:
                with closing(http.client.HTTPConnection("127.0.0.1", api.port, timeout=3)) as conn:
                    conn.request(
                        method, path, json.dumps(data).encode() if data is not None else None, headers or {}
                    )
                    with conn.getresponse() as response:
                        result.append((response.status, json.load(response)))
            except Exception as error:
                result.append(error)

        thread = threading.Thread(target=work)
        thread.start()
        deadline = time.monotonic() + 4
        while thread.is_alive() and time.monotonic() < deadline:
            api.drain()
            thread.join(0.01)
        self.assertTrue(result)
        if isinstance(result[0], Exception):
            raise result[0]
        return result[0]

    def test_token_required_metadata_only_and_rotation(self):
        api = LocalAPI(self.app, 0)
        self.addCleanup(api.close)
        self.assertEqual(self.request(api, "/v1/status")[0], 401)
        auth = {"Authorization": "Bearer " + api.token, "Content-Type": "application/json"}
        self.assertNotIn(api.token.encode(), (self.store.root / "integration-token.dpapi").read_bytes())
        self.assertEqual(
            self.request(api, "/v1/status", headers={**auth, "Origin": "http://example.test"})[0], 403
        )
        self.assertEqual(self.request(api, "/v1/status", headers={**auth, "Host": "example.test"})[0], 403)
        code, body = self.request(
            api,
            "/v1/profiles",
            method="POST",
            headers=auth,
            data={"name": "Private", "folder": "Examples", "tags": ["QA"]},
        )
        self.assertEqual(code, 201)
        pid = body["id"]
        self.assertEqual(self.request(api, "/v1/groups", headers=auth), (200, {"groups": ["Examples"]}))
        (record,) = self.request(api, "/v1/profiles", headers=auth)[1]["profiles"]
        self.assertEqual(set(record), {"id", "name", "folder", "tags", "label", "state"})
        self.assertEqual(record["id"], pid)
        self.assertEqual(
            self.request(
                api, "/v1/profiles", method="POST", headers=auth, data={"name": "X", "proxy": "secret"}
            )[0],
            400,
        )
        self.assertEqual(self.request(api, "/v1/unknown", headers=auth)[0], 404)
        api.token = api_token(self.store.root, rotate=True)
        self.assertEqual(self.request(api, "/v1/status", headers=auth)[0], 401)
        self.assertEqual(api.token, api_token(self.store.root))

    def test_failed_port_change_keeps_running_api_and_saved_settings(self):
        runtime = ManagerRuntime(self.app, ManagerSettings())
        runtime.api = LocalAPI(self.app, 0)
        self.addCleanup(runtime.api.close)
        original = replace(runtime.options, api_enabled=True, api_port=runtime.api.port)
        original.save(self.app.appearance_path, Appearance())
        runtime.options = original
        with socket.socket() as reserved:
            reserved.bind(("127.0.0.1", 0))
            reserved.listen()
            with self.assertRaises(OSError):
                runtime.save(replace(original, api_port=reserved.getsockname()[1]), Appearance())
        self.assertEqual(ManagerSettings.load(self.app.appearance_path), original)
        self.assertEqual(runtime.api.port, original.api_port)
        self.assertEqual(
            self.request(runtime.api, "/v1/status", headers={"Authorization": "Bearer " + runtime.api.token})[
                0
            ],
            200,
        )

    def test_team_server_accepts_authenticated_traffic_and_releases_port(self):
        path = self.store.root / "team.sqlite"
        store = TeamStore(path)
        try:
            token = store.bootstrap()["token"]
        finally:
            store.close()
        server = ManagedServer(path, 0)
        port = server.server.server_port
        try:
            server.start()
            client = TeamClient(f"http://127.0.0.1:{port}", token)
            self.assertEqual(client.call("list"), [])
        finally:
            server.close()
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", port), timeout=0.3)

    def test_second_windows_process_delivers_link_to_existing_workspace(self):
        from exradrect.link_requests import receive
        from exradrect.platform_win import InstanceLock

        root=self.store.root
        lock=InstanceLock(root/"manager.lock")
        self.addCleanup(lock.close)
        entry=Path(__file__).resolve().parents[1]/"tools"/"windows_entry.py"
        url="https://example.invalid/handoff?test=temporary"
        child=subprocess.run([sys.executable,str(entry),"--data",str(root),"--open-url",url],
                             cwd=root,capture_output=True,timeout=10)
        self.assertEqual(child.returncode,0,child.stderr)
        self.assertEqual(receive(root),url)
        self.assertIsNone(receive(root))

    def test_source_and_version_for_manager_updates(self):
        with patch("urllib.request.build_opener") as opened:
            opened.return_value.open.return_value = io.BytesIO(b'{"tag_name":"v999.0.1"}')
            self.assertEqual(update_info("direct"), ("v999.0.1", True))
            self.assertEqual(opened.call_args.args[0].proxies, {})
            request = opened.return_value.open.call_args.args[0]
            self.assertEqual(
                request.full_url, "https://api.github.com/repos/Depmaster60/Exradrect/releases/latest"
            )
            opened.return_value.open.return_value = io.BytesIO(b'{"tag_name":"untrusted"}')
            with self.assertRaises(ValueError):
                update_info("system")
            with self.assertRaises(ValueError):
                update_info("41")
