"""Domain decisions on the local TCP proxy and optional per-profile counters."""

from collections import Counter
import threading
import time

from .manager_settings import domain_name


class SiteActivity:
    def __init__(self, store, options):
        self.store = store
        self.lock = threading.Lock()
        self.pending = {}
        self.generation = 0
        self.dropped = 0
        self.set_options(options)
        # Deleted domain text should not persist in freed table or index cells.
        store.db.execute("PRAGMA secure_delete=ON")
        store.db.execute("""CREATE TABLE IF NOT EXISTS site_activity(
            profile TEXT NOT NULL,host TEXT NOT NULL,connections INTEGER,blocked INTEGER,
            sent INTEGER,received INTEGER,last REAL,PRIMARY KEY(profile,host))""")
        store.db.execute("""CREATE TRIGGER IF NOT EXISTS remove_profile_activity AFTER DELETE ON profiles
            BEGIN DELETE FROM site_activity WHERE profile=OLD.id; END""")

    def set_options(self, options):
        with self.lock:
            if getattr(self, "enabled", False) != options.record_sites:
                self.generation += 1
            self.default_dns = options.default_dns
            self.enabled = options.record_sites
            self.blocked = frozenset(options.block_domains)

    @property
    def active(self):
        return self.enabled or bool(self.blocked) or bool(self.default_dns)

    def begin(self, pid, host):
        host = domain_name(host)
        parts = host.split(".")
        with self.lock:
            deny = any(".".join(parts[pos:]) in self.blocked for pos in range(len(parts)))
            ticket = (pid, host, self.generation) if self.enabled else None
        if deny:
            self.record(ticket, "blocked")
        return not deny, ticket

    def record(self, ticket, kind=None, sent=0, received=0):
        if ticket is None:
            return
        pid, host, generation = ticket
        with self.lock:
            if not self.enabled or generation != self.generation:
                return
            key = (pid, host)
            if key not in self.pending and len(self.pending) >= 8192:
                self.dropped += 1
                return
            counts = self.pending.setdefault(key, Counter())
            if kind:
                counts[kind] += 1
            counts["sent"] += sent
            counts["received"] += received
            counts["last"] = time.time()

    def flush(self):
        # SQLite is only used by the manager thread. Leave the batch intact if the write fails.
        with self.lock:
            if not self.pending:
                return
            with self.store.db:
                self.store.db.executemany(
                    """INSERT INTO site_activity SELECT ?,?,?,?,?,?,? WHERE EXISTS(SELECT 1 FROM profiles WHERE id=?)
                    ON CONFLICT(profile,host) DO UPDATE SET connections=connections+excluded.connections,
                    blocked=blocked+excluded.blocked,sent=sent+excluded.sent,received=received+excluded.received,
                    last=MAX(last,excluded.last)""",
                    [
                        (pid, host, c["connections"], c["blocked"], c["sent"], c["received"], c["last"], pid)
                        for (pid, host), c in self.pending.items()
                    ],
                )
            self.pending.clear()

    def rows(self):
        self.flush()
        return self.store.db.execute("""SELECT profile,host,connections,blocked,sent,received,last
            FROM site_activity ORDER BY last DESC LIMIT 1000""").fetchall()

    def clear(self):
        with self.lock:
            with self.store.db:
                self.store.db.execute("DELETE FROM site_activity")
            self.pending.clear()
            self.generation += 1
            self.dropped = 0
        # Old committed pages can still contain domain names in WAL mode.
        busy, _, _ = self.store.db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        if busy:
            raise RuntimeError(
                "Записи удалены. Закройте программы, читающие базу, и повторите очистку журнала доменов."
            )
