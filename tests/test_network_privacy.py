"""Privacy boundaries of profile routing and the optional local activity history."""
import sqlite3
import tempfile
import unittest

from exradrect.manager_settings import ManagerSettings
from exradrect.model import browser_arguments, validate
from exradrect.site_activity import SiteActivity
from exradrect.store import Store


class NetworkPrivacyTests(unittest.TestCase):
    def test_proxy_resolver_allows_only_its_next_hop(self):
        upstream = {"scheme": "http", "host": "proxy.example", "port": 8080, "auth": "none"}
        local = {"scheme": "socks5", "host": "127.0.0.1", "port": 12001, "auth": "none"}

        def rules(config, relay=None):
            return [arg for arg in browser_arguments("test-profile", config, relay)
                    if arg.startswith("--host-resolver-rules=")]

        self.assertEqual(rules({}), [])
        self.assertEqual(rules({"proxy": upstream}), ["--host-resolver-rules=MAP * ^NOTFOUND, EXCLUDE proxy.example"])
        for config in ({}, {"proxy": upstream}):
            self.assertEqual(rules(config, local), ["--host-resolver-rules=MAP * ^NOTFOUND, EXCLUDE 127.0.0.1"])
        scoped = {**upstream, "host": "fe80::1%5"}
        self.assertEqual(validate({"proxy": scoped})["proxy"], scoped)
        with self.assertRaises(ValueError):
            rules({"proxy": scoped})
        self.assertEqual(rules({"proxy": scoped}, local), rules({}, local))
        for host in ("fe80::1%bad interface", "fe80::1%bad,zone", "proxy..example", "300.0.0.1"):
            with self.subTest(host=host), self.assertRaises(ValueError):
                rules({"proxy": {**upstream, "host": host}})

    def test_clear_erases_previous_wal_and_preserves_other_profile_data(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(folder)
            try:
                alpha, beta = store.create_many([{"name": "Alpha"}, {"name": "Beta"}])
                activity = SiteActivity(store, ManagerSettings(record_sites=True))
                label = "private-traffic-fixture.example"
                first = activity.begin(alpha, label)[1]
                second = activity.begin(beta, label)[1]
                activity.record(first, "connections", sent=5)
                activity.record(second, "connections", sent=9)
                self.assertEqual({r["profile"]: r["sent"] for r in activity.rows()}, {alpha: 5, beta: 9})
                db = store.root / "metadata.sqlite"
                wal = store.root / "metadata.sqlite-wal"
                self.assertIn(label.encode(), wal.read_bytes())
                store.db.execute("PRAGMA wal_checkpoint(FULL)").fetchone()
                self.assertIn(label.encode(), db.read_bytes())
                activity.clear()
                activity.record(first, received=32)
                self.assertEqual(activity.rows(), [])
                for file in (db, wal):
                    if file.exists():
                        self.assertNotIn(label.encode(), file.read_bytes())
                self.assertEqual({p["id"] for p in store.list()}, {alpha, beta})
            finally:
                store.close()

    def test_scoped_ipv6_history_does_not_persist_interface_or_free_text(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(folder)
            try:
                pid, = store.create_many([{"name": "Scope"}])
                activity = SiteActivity(store, ManagerSettings(record_sites=True, block_domains=("fe80::1234",)))
                self.assertFalse(activity.begin(pid, "fe80::1234%fixture-interface")[0])
                self.assertEqual([row["host"] for row in activity.rows()], ["fe80::1234"])
                with self.assertRaises(ValueError):
                    activity.begin(pid, "fe80::1234%scope?private=value")
                self.assertEqual(len(activity.rows()), 1)
            finally:
                store.close()

    def test_busy_activity_reader_reports_incomplete_checkpoint_and_can_retry(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(folder)
            reader = sqlite3.connect(store.root / "metadata.sqlite")
            try:
                pid, = store.create_many([{"name": "Profile"}])
                activity = SiteActivity(store, ManagerSettings(record_sites=True))
                activity.record(activity.begin(pid, "fixture.example")[1], "connections")
                activity.flush()
                store.db.execute("PRAGMA busy_timeout=10")
                reader.execute("BEGIN")
                reader.execute("SELECT host FROM site_activity").fetchall()
                with self.assertRaisesRegex(RuntimeError, "повторите"):
                    activity.clear()
                self.assertEqual(activity.rows(), [])
                reader.rollback()
                activity.clear()
                self.assertEqual(activity.rows(), [])
            finally:
                reader.close()
                store.close()
