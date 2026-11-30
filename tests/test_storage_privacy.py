import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from exradrect import archives, observations
from exradrect.lifecycle import Lifecycle
from exradrect.service import Profiles
from exradrect.store import Store, safe_tree
from exradrect.team_client import TeamClient
from exradrect.team_store import TeamError, TeamStore
from exradrect.templates import Templates


class StoragePrivacyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Store(self.root / "workspace")
        self.addCleanup(self.store.close)
        browser = self.root / "browser.exe"
        browser.write_bytes(b"temporary identity")
        self.life = Lifecycle(self.store, str(browser), scanner=lambda: [])
        self.profiles = Profiles(self.store, self.life)

    def test_copies_and_existing_templates_do_not_inherit_url_authorization(self):
        urls = [
            "https://example.test/path?tag=a%20b&Access%5FToken=PRIVATE&tag=two#chapter",
            "https://example.test/#/route?ID_TOKEN=PRIVATE&tab=home",
            "https://example.test/#access_token=PRIVATE&theme=blue",
        ]
        clean = [
            "https://example.test/path?tag=a%20b&tag=two#chapter",
            "https://example.test/#/route?tab=home",
            "https://example.test/#theme=blue",
        ]
        (original,) = self.store.create_many([{"start_pages": urls}])
        duplicate = self.profiles.duplicate(original)
        config = json.loads(self.store.get(original)["config"])
        templates = Templates(self.store)
        template = templates.save("New template", config)
        self.assertNotIn("PRIVATE", templates.list()[0]["config"])
        with self.store.db:
            self.store.db.execute("UPDATE templates SET config=? WHERE id=?", (json.dumps(config), template))
        (derived,) = templates.create(template, "Imported template", 1)
        for pid in (duplicate, derived):
            self.assertEqual(json.loads(self.store.get(pid)["config"])["start_pages"], clean)
        self.assertEqual(json.loads(self.store.get(original)["config"])["start_pages"], urls)
        plain = self.root / "share.json"
        self.profiles.export([original], plain)
        self.assertEqual(
            json.loads(plain.read_text(encoding="utf-8"))["profiles"][0]["start_pages"],
            ["https://example.test/path", "https://example.test/", "https://example.test/"],
        )

    def test_browser_and_backup_require_private_file_tree(self):
        first, second = self.store.create_many([{}, {}])
        first_dir, second_dir = self.store.path(first), self.store.path(second)
        for path in (first_dir, second_dir):
            (path / "Default").mkdir(parents=True)
        local = first_dir / "Default" / "fixture"
        local.write_bytes(b"one profile")
        (first_dir / "Default" / "local-name").hardlink_to(local)
        safe_tree(first_dir, private=True)
        (second_dir / "Default" / "other-name").hardlink_to(local)
        with self.assertRaisesRegex(ValueError, "жёсткую ссылку"), patch("subprocess.Popen") as launch:
            self.life.start(second)
        launch.assert_not_called()
        target = self.root / "test-backup"
        with self.assertRaisesRegex(ValueError, "жёсткую ссылку"):
            archives.backup(self.store, self.life, first, target)
        self.assertFalse(target.exists())
        self.assertEqual(local.read_bytes(), b"one profile")

    def test_metadata_and_sqlite_sidecars_remain_private(self):
        sentinel = self.root / "target"
        sentinel.write_bytes(b"synthetic private data")
        for filename in ("metadata.sqlite", "metadata.sqlite-wal", "metadata.sqlite-shm", "events.jsonl"):
            with self.subTest(filename=filename):
                location = self.root / filename.replace(".", "-")
                location.mkdir()
                (location / filename).hardlink_to(sentinel)
                with self.assertRaises(ValueError):
                    Store(location)
        (self.root / "team.sqlite-journal").hardlink_to(sentinel)
        with self.assertRaises(ValueError):
            TeamStore(self.root / "team.sqlite")
        self.assertEqual(sentinel.read_bytes(), b"synthetic private data")

    def test_backup_self_verification_stays_in_memory(self):
        (pid,) = self.store.create_many([{"name": "Original"}])
        data = self.store.path(pid) / "Default"
        data.mkdir(parents=True)
        (data / "Cookies").write_bytes(b"synthetic-site-token")
        target = self.root / "full.backup"
        with patch("exradrect.archives.extract_verified", side_effect=AssertionError("plaintext staging")):
            archives.backup(self.store, self.life, pid, target)
        self.assertNotIn(b"synthetic-site-token", target.read_bytes())
        restored = archives.restore(self.store, self.life, target)
        self.assertNotEqual(restored, pid)
        self.assertEqual(
            (self.store.path(restored) / "Default" / "Cookies").read_bytes(), b"synthetic-site-token"
        )

    def test_observation_reports_are_checked_against_profile_id(self):
        first, second = self.store.create_many([{}, {}])
        cfg = json.loads(self.store.get(first)["config"])
        observations.save_observation(self.store, first, cfg, {"cpu": 4})
        source = observations.path_for(self.store, first)
        other = observations.path_for(self.store, second)
        other.write_bytes(source.read_bytes())
        self.assertIsNone(observations.latest(self.store, second, cfg))
        self.assertIsNotNone(observations.latest(self.store, first, cfg))

    def test_event_log_only_accepts_known_events_and_profile_ids(self):
        from exradrect.manager_tools import event_text

        (pid,) = self.store.create_many([{}])
        self.store.event("secret_marker", pid)
        self.store.event("created", "synthetic-session-token")
        contents = (self.store.root / "events.jsonl").read_text(encoding="utf8")
        self.assertNotIn("secret_marker", contents)
        self.assertNotIn("synthetic-session-token", contents)
        old_event = json.dumps({"profile": pid, "time": 1, "event": "secret_marker"})
        (self.store.root / "events.jsonl.1").write_text(old_event, encoding="utf8")
        self.assertNotIn("secret_marker", event_text(self.store))

    def test_private_config_stops_before_team_transport(self):
        client = TeamClient("http://127.0.0.1:18744", "fixture")
        client.opener = Mock()
        (pid,) = self.store.create_many([{}])
        for cfg in (
            {"start_pages": ["https://example.test/?token=PRIVATE"]},
            {"blocked_domains": ["private.example"]},
            {"dns_server": "https://resolver.example/dns-query"},
        ):
            for action in ("create", "publish"):
                with self.subTest(action=action, cfg=cfg), self.assertRaises(TeamError):
                    client.call(action, id=pid, config=cfg)
        client.opener.open.assert_not_called()

    @unittest.skipUnless(os.name == "nt", "Windows junctions")
    def test_reject_redirected_profile_parent_and_nested_directory(self):
        import _winapi

        first, second = self.store.create_many([{}, {}])
        external = self.root / "other-workspace"
        external.mkdir()
        original = self.store.root / "profiles"
        saved = self.store.root / "saved-profiles"
        original.rename(saved)
        try:
            _winapi.CreateJunction(str(external), str(original))
            try:
                with self.assertRaises(ValueError):
                    self.store.path(first)
            finally:
                original.rmdir()
        finally:
            saved.rename(original)
        directory = self.store.path(first)
        directory.mkdir()
        target = self.store.path(second)
        target.mkdir()
        link = directory / "Default"
        _winapi.CreateJunction(str(target), str(link))
        try:
            with self.assertRaises(ValueError):
                safe_tree(directory, private=True)
        finally:
            link.rmdir()
