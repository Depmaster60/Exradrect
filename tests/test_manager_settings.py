"""Local preferences, privacy, reversible maintenance and portable transfer."""

from dataclasses import replace
import json
import subprocess
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from exradrect.appearance import Appearance
from exradrect.lifecycle import Lifecycle
from exradrect.manager_runtime import ManagerRuntime
from exradrect.manager_settings import ManagerSettings
from exradrect.manager_tools import clear_caches, event_text
from exradrect.portable_settings import gcm, restore, seal, snapshot, unseal
from exradrect.service import Profiles
from exradrect.store import Store
from exradrect import link_requests, windows_settings


class ManagerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(tmp.name)
        self.addCleanup(self.store.close)
        self.path = self.store.root / "appearance.json"
        self.options = ManagerSettings()
        self.life = Lifecycle(self.store, "", scanner=lambda: [])
        self.app = SimpleNamespace(
            store=self.store,
            life=self.life,
            root=MagicMock(),
            tr=str,
            guard=lambda fn: fn(),
            service=Profiles(self.store, self.life),
            appearance=Appearance(),
            _undo_deleted=[],
            _sync_undo=lambda: None,
            message=MagicMock(),
        )
        self.runtime = ManagerRuntime(self.app, self.options)

    def test_migrate_old_preferences_and_preserve_manager_options(self):
        self.path.write_text('{"theme":"light","language":"en","compact":true}')
        self.assertEqual(ManagerSettings.load(self.path), self.options)
        options = replace(
            self.options,
            route="require",
            block_domains=("BÜCHER.example.", "xn--bcher-kva.example"),
            default_dns="2001:db8::1",
            api_port=18748,
        )
        look = replace(Appearance.load(self.path), zoom=125, accent="#123456")
        options.save(self.path, look)
        replace(look, summary=False).save(self.path)
        self.assertEqual(ManagerSettings.load(self.path), options)
        self.assertEqual(options.block_domains, ("xn--bcher-kva.example",))
        self.assertEqual(options.default_dns, "tls://[2001:db8::1]")
        self.assertTrue(Appearance.load(self.path).compact)
        self.assertEqual(Appearance.load(self.path).accent, "#123456")

    def test_reject_invalid_preferences(self):
        for kw in (
            {"volume": True},
            {"route": "unknown"},
            {"retention_days": 2},
            {"api_port": 0},
            {"default_dns": "udp://example.test"},
            {"block_domains": ["https://name/"]},
            {"manager_proxy": "http://user@host"},
            {"sounds": 1},
            {"parallel": 0},
        ):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                replace(self.options, **kw)
        self.path.write_text('{"manager":[]}')
        with self.assertRaises(ValueError):
            ManagerSettings.load(self.path)

    def test_rules_and_history_are_independent_and_clear_invalidates_inflight(self):
        (pid,) = self.store.create_many([{}])
        activity = self.runtime.activity
        activity.set_options(replace(self.options, block_domains=("example.test",)))
        self.assertEqual(activity.begin(pid, "sub.example.test."), (False, None))
        self.assertEqual(activity.rows(), [])
        activity.set_options(replace(self.options, record_sites=True, block_domains=("example.test",)))
        self.assertFalse(activity.begin(pid, "deep.sub.EXAMPLE.test.")[0])
        allowed, ticket = activity.begin(pid, "otherexample.test")
        self.assertTrue(allowed)
        activity.record(ticket, "connections", sent=8, received=12)
        values = {r["host"]: tuple(r)[2:6] for r in activity.rows()}
        self.assertEqual(values, {"deep.sub.example.test": (0, 1, 0, 0), "otherexample.test": (1, 0, 8, 12)})
        activity.clear()
        activity.record(ticket, received=99)
        self.assertFalse(activity.rows())
        ticket = activity.begin(pid, "later.test")[1]
        activity.record(ticket, "connections")
        activity.flush()
        self.app.service.trash(pid)
        self.app.service.purge(pid)
        activity.record(ticket, received=100)
        self.assertFalse(activity.rows())

    def test_cache_cleanup_and_event_export_preserve_private_data(self):
        pid, busy = self.store.create_many([{"name": "First"}, {"name": "Second"}])
        for key in (pid, busy):
            data = self.store.path(key) / "Default"
            (data / "Cache").mkdir(parents=True)
            (data / "Cache" / "test").write_text("cache")
            (data / "Cookies").write_text("site")
        self.store.state(busy, "recovery")
        self.assertEqual(clear_caches(self.store, self.life), (1, 1))
        self.assertTrue((self.store.path(busy) / "Default" / "Cache").exists())
        self.assertEqual((self.store.path(pid) / "Default" / "Cookies").read_text(), "site")
        self.store.event("invalid/private-query", pid)
        self.assertIn(pid, event_text(self.store))
        self.assertNotIn("query", event_text(self.store))

    def test_windows_incoming_links_are_private_and_expire(self):
        url = "https://example.test/path?secret=fixture"
        link_requests.submit(self.store.root, url)
        file = next(link_requests.inbox(self.store.root).iterdir())
        self.assertNotIn(b"fixture", file.read_bytes())
        self.assertEqual(link_requests.receive(self.store.root), url)
        link_requests.submit(self.store.root, url)
        with patch("exradrect.link_requests.time.time", return_value=time.time() + 1200):
            self.assertIsNone(link_requests.receive(self.store.root))
        for value in (
            "file:///C:/x",
            "https://user:pass@host/",
            "https://@host/",
            'https://x/" --other',
            "--data",
            "https://abc:bad/",
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                link_requests.checked_url(value)

    def test_registration_is_scoped_and_quotes_paths(self):
        with (
            patch.object(windows_settings.winreg, "CreateKeyEx") as key,
            patch.object(windows_settings.winreg, "SetValueEx") as write,
            patch.object(windows_settings, "open_os_page") as panel,
            patch.object(windows_settings.ctypes.windll.shell32, "SHChangeNotify"),
        ):
            windows_settings.register_links(self.store.root, "C:/Browser Folder/chrome.exe")
            panel.assert_called_once_with("defaultapps")
            self.assertTrue(all("UserChoice" not in str(call) for call in key.call_args_list))
            values = [args.args[-1] for args in write.call_args_list]
            command = next(v for v in values if "--open-url" in v)
            self.assertTrue(command.endswith(' --open-url "%1"'))
            self.assertIn('"C:/Browser Folder/chrome.exe"', command)
            self.assertIn(windows_settings.app_id(self.store.root) + ".URL", values)
            windows_settings.set_autostart(self.store.root, "", True)
            self.assertEqual(
                write.call_args.args[-1],
                subprocess.list2cmdline(windows_settings.manager_command(self.store.root)),
            )

    def test_archive_roundtrip_new_ids_canonical_names_and_validation(self):
        (pid,) = self.store.create_many(
            [{"name": "Example", "folder": "Research", "start_pages": ["https://example.test/a?private=x#b"]}]
        )
        with self.store.db:
            self.store.db.execute("INSERT INTO workspace_folders VALUES(?,?,?)", ("Research", None, None))
        doc = snapshot(self.store)
        self.assertEqual(doc["profiles"][0]["start_pages"], ["https://example.test/a"])
        doc["groups"][0][0] = doc["profiles"][0]["folder"] = "RESEARCH"
        doc["templates"] = [["Reusable", doc["profiles"][0]]]
        self.path.write_bytes(seal(doc, "password-for-test"))
        self.assertNotIn(b"Example", self.path.read_bytes())
        with self.assertRaises(ValueError):
            unseal(self.path, "wrong password")
        (copy,) = restore(self.store, unseal(self.path, "password-for-test"))
        self.assertNotEqual(copy, pid)
        self.assertEqual(json.loads(self.store.get(copy)["config"])["folder"], "Research")
        self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM workspace_folders").fetchone()[0], 1)
        doc["groups"].append(["bad", [], {}])
        with self.assertRaises(ValueError):
            restore(self.store, doc)
        self.assertEqual(len(self.store.list()), 2)
        blob = bytearray(self.path.read_bytes())
        blob[-1] ^= 1
        self.path.write_bytes(blob)
        with self.assertRaises(ValueError):
            unseal(self.path, "password-for-test")

    def test_aes_gcm_test_vector(self):
        output, tag = gcm(bytes(16), bytes(16), bytes(12), bytes(16), True)
        self.assertEqual(output.hex(), "0388dace60b6a392f328c2b971b2fe78")
        self.assertEqual(tag.hex(), "ab6e47d42cec13bdf53a67b21257bddf")

    def test_damaged_settings_block_even_proxied_launch(self):
        self.runtime.settings_error = True
        with self.assertRaisesRegex(ValueError, "сохраните"):
            self.runtime.before_launch("pending", {"name": "Example", "proxy": {"scheme": "http"}})

    def test_route_gate_bulk_queue_and_cancellation(self):
        ids = self.store.create_many([{"name": str(i)} for i in range(3)])
        self.runtime.options = replace(self.options, parallel=1, route="require")
        with self.assertRaises(ValueError):
            self.runtime.before_launch(ids[0], {"name": "Test", "proxy": None})
        self.runtime.options = replace(self.runtime.options, route="ask")
        with patch("exradrect.manager_runtime.messagebox.askyesno", return_value=False):
            self.assertFalse(self.runtime.before_launch(ids[0], {"name": "Test", "proxy": None}))
        self.assertTrue(self.runtime.before_launch(ids[0], {"proxy": {"scheme": "http"}}))
        started = []

        def launch(pid):
            self.store.state(pid, "starting")
            started.append(pid)

        self.app.launch_profile = launch
        self.runtime.enqueue(ids + ids)
        self.assertEqual(started, [ids[0]])
        self.runtime.enqueue(ids)
        self.runtime.pump()
        self.assertEqual(started, [ids[0]])
        self.assertTrue(self.runtime.cancel(ids[2]))
        self.store.state(ids[0], "running")
        self.runtime.pump()
        self.assertEqual(started, ids[:2])

    def test_retention_only_removes_expired_trash_after_opt_in(self):
        old, new, untouched = self.store.create_many([{"name": str(i)} for i in range(3)])
        self.app.service.trash_many([old, new])
        with self.store.db:
            self.store.db.execute("UPDATE profiles SET trashed=? WHERE id=?", (time.time() - 10 * 86400, old))
        self.runtime.tick()
        self.assertEqual(len(self.store.list(True)), 2)
        self.app._undo_deleted = [old, new]
        self.runtime.options = replace(self.options, retention_days=7)
        self.runtime.tick()
        self.assertEqual(self.app._undo_deleted, [new])
        self.assertEqual([p["id"] for p in self.store.list(True)], [new])
        self.assertEqual([p["id"] for p in self.store.list()], [untouched])

    def test_clean_resume_and_pending_cancel(self):
        (pid,) = self.store.create_many([{"name": "Session"}])
        self.runtime.options = replace(self.options, reopen=True)
        self.store.state(pid, "running", [], False)
        self.app.life = MagicMock()
        self.app.life.stop.side_effect = lambda key: self.store.state(key, "stopped", [], True)
        self.runtime.waiting.append("queued")
        self.app._geo_launches = {"queued": object()}
        with patch("exradrect.manager_runtime.messagebox.askyesno", return_value=True):
            self.assertTrue(self.runtime.request_quit())
        self.assertFalse(self.app._geo_launches)
        self.assertFalse(self.runtime.waiting)
        self.app.root.after.call_args.args[1]()
        self.assertEqual(json.loads(self.runtime.resume_path.read_text()), [pid])
        self.app.root.destroy.assert_called_once()
        self.app.launch_profile = MagicMock()
        self.runtime.resume()
        self.app.launch_profile.assert_called_once_with(pid)
