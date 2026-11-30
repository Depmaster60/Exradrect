"""Credential ownership and revocation on disposable Windows data."""
import http.client
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from exradrect.archives import backup, restore
from exradrect.local_api import LocalAPI, api_token
from exradrect.platform_win import protect, unprotect
from exradrect.proxy_check import ProxyInput
from exradrect.proxy_library import ProxyLibrary
from exradrect.proxy_vault import load_proxy, secret_path
from exradrect.service import Profiles
from exradrect.store import Store


class CredentialIsolationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = Store(self.root)
        self.addCleanup(self.store.close)
        self.life = SimpleNamespace(idle=lambda pid, **_: self.store.get(pid), browser_identity=lambda: "fixture")
        self.profiles = Profiles(self.store, self.life)
        self.first = ProxyInput("http", "127.0.0.1", 8080, "first", "first-fixture")
        self.second = ProxyInput("http", "127.0.0.1", 8080, "second", "second-fixture")

    def test_same_endpoint_cannot_borrow_another_profiles_secret(self):
        a = self.profiles.create_authenticated({"name": "A"}, self.first)
        b = self.profiles.create_authenticated({"name": "B"}, self.second)
        endpoint = json.loads(self.store.get(b)["config"])["proxy"]
        secret_path(self.store, b).write_bytes(secret_path(self.store, a).read_bytes())
        with self.assertRaises(ValueError):
            load_proxy(self.store, b, endpoint)
        self.assertEqual(load_proxy(self.store, a, endpoint), self.first)

    def test_legacy_vault_migrates_and_backup_rebinds_to_new_profile(self):
        a = self.profiles.create_authenticated({"name": "A"}, self.first)
        endpoint = json.loads(self.store.get(a)["config"])["proxy"]
        vault = secret_path(self.store, a)
        vault.write_bytes(protect(json.dumps({"version": 1, **vars(self.first)}).encode()))
        self.assertEqual(load_proxy(self.store, a, endpoint), self.first)
        self.assertEqual(json.loads(unprotect(vault.read_bytes()))["owner"], a)
        target = self.root / "backup"
        backup(self.store, self.life, a, target)
        b = restore(self.store, self.life, target)
        self.assertNotEqual(a, b)
        self.assertEqual(load_proxy(self.store, b, endpoint), self.first)
        self.assertEqual(json.loads(unprotect(secret_path(self.store, b).read_bytes()))["owner"], b)

    def test_library_same_endpoint_cannot_borrow_secrets_or_rotation_urls(self):
        library = ProxyLibrary(self.store)
        library.add([(self.first, [], "", "https://example.test/?key=one"),
                     (self.second, [], "", "https://example.test/?key=two")])
        self.assertNotIn("binding", library.rows()[0])
        self.assertFalse(any("fixture" in str(row) or "?key=" in str(row) for row in library.rows()))
        with self.store.db:
            self.store.db.execute("UPDATE proxy_library SET secret=(SELECT secret FROM proxy_library WHERE id=1) WHERE id=2")
        for method in (library.credentials, library.rotation_url):
            with self.assertRaises(ValueError):
                method(2)
        self.assertEqual(library.credentials(1), self.first)

    def test_library_migrates_legacy_row_in_existing_transaction(self):
        library = ProxyLibrary(self.store)
        library.add([(self.first, [], "", "")])
        legacy = protect(json.dumps({**vars(self.first), "rotation": ""}).encode())
        with self.store.db:
            self.store.db.execute("UPDATE proxy_library SET secret=?,binding=NULL WHERE id=1", (legacy,))
        self.assertEqual(library.add([(self.first, [], "", "")]), (0, 1))
        row = self.store.db.execute("SELECT secret,binding FROM proxy_library WHERE id=1").fetchone()
        self.assertTrue(row["binding"])
        self.assertEqual(row["binding"], json.loads(unprotect(row["secret"]))["binding"])
        self.assertEqual(library.credentials(1), self.first)

    def test_rotated_key_cannot_complete_an_already_queued_http_request(self):
        app = SimpleNamespace(store=self.store, root=Mock())
        api = LocalAPI(app, 0)
        self.addCleanup(api.close)
        answer = []
        connection = http.client.HTTPConnection("127.0.0.1", api.port, timeout=5)
        self.addCleanup(connection.close)
        def request():
            connection.request("GET", "/v1/profiles", headers={"Authorization": "Bearer " + api.token})
            with connection.getresponse() as response:
                answer.append((response.status, json.load(response)))
        worker = threading.Thread(target=request)
        worker.start()
        try:
            pending = api.requests.get(timeout=3)
            api.token = api_token(self.root, rotate=True)
            api.requests.put_nowait(pending)
            api.drain()
        finally:
            worker.join(6)
        self.assertEqual(answer, [(401, {"error": "invalid_token"})])

    def test_api_key_hardlink_cannot_import_a_different_workspaces_token(self):
        api_token(self.root)
        other = self.root / "different-store"
        other.mkdir()
        os.link(self.root / "integration-token.dpapi", other / "integration-token.dpapi")
        with self.assertRaises(ValueError):
            api_token(other)
