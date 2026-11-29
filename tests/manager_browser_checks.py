"""Launch a real Chromium profile against private loopback DNS and HTTP fixtures."""

import argparse
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
import threading
import time

from exradrect.lifecycle import Lifecycle
from exradrect.manager_settings import ManagerSettings
from exradrect.platform_win import discover_browser
from exradrect.site_activity import SiteActivity
from exradrect.store import Store
from tests.test_profile_resolver import DNSFixture
from tests.test_proxy_auth import Server
from tools.verify_contexts import stop_controller


def main(browser):
    requests = []

    class Origin(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            requests.append(self.path)
            body = b"<html><body>profile route OK</body></html>"
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with ExitStack() as stack:
        folder = stack.enter_context(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))
        store = Store(folder)
        stack.callback(store.close)
        dns = stack.enter_context(Server(("127.0.0.1", 0), DNSFixture))
        dns.questions = []
        origin = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Origin))
        for server in (dns, origin):
            threading.Thread(target=server.serve_forever, daemon=True).start()
            stack.callback(server.shutdown)
        life = Lifecycle(store, browser)
        activity = SiteActivity(
            store,
            ManagerSettings(
                default_dns=f"tcp://127.0.0.1:{dns.server_address[1]}",
                record_sites=True,
                block_domains=("blocked.invalid",),
            ),
        )
        life.site_activity = activity
        base = f"http://allowed.invalid:{origin.server_port}"
        (pid,) = store.create_many(
            [
                {
                    "name": "Routing acceptance",
                    "environment": {"timezone": "Etc/UTC"},
                    "start_pages": [base + "/configured"],
                    "blocked_domains": ["private.invalid"],
                }
            ]
        )
        config = store.get(pid)["config"]
        life.start(pid, open_url=base + "/requested")
        control = life.controllers[pid]
        try:
            deadline = time.monotonic() + 15
            while "/requested" not in requests and time.monotonic() < deadline:
                time.sleep(0.1)
            assert "/requested" in requests and "/configured" not in requests, requests
            assert "allowed.invalid" in dns.questions
            for domain in ("sub.blocked.invalid", "private.invalid"):
                try:
                    control.open_page(f"http://{domain}:{origin.server_port}/denied")
                except RuntimeError as exc:
                    assert "net::ERR_" in str(exc), exc
                else:
                    raise AssertionError("Blocked domain unexpectedly opened")
                assert domain not in dns.questions
                assert "/denied" not in requests
            rows = {r["host"]: r for r in activity.rows()}
            assert rows["allowed.invalid"]["connections"] > 0
            assert all(rows[domain]["blocked"] > 0 for domain in ("sub.blocked.invalid", "private.invalid"))
            assert store.get(pid)["config"] == config
            print(
                "PASS: real profile followed private DNS, honored URL handoff, applied both block lists and recorded TCP counters",
                flush=True,
            )
        finally:
            stop_controller(control, [])
            life.reconcile()
            for relay in life.relays.values():
                relay.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", type=Path)
    options = parser.parse_args()
    main(str(options.browser.resolve(strict=True)) if options.browser else discover_browser())
