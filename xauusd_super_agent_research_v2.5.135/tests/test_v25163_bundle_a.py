"""v2.5.163 Bundle A — the test suite stops polluting the real
webhook history (audit L1).

The dispatch path records every outcome in the history JSONL under
webhook_alerts.DATA_DIR, which defaults to the tree's real data/
dir. The history test classes patch DATA_DIR to a temp dir, but the
dispatch-path test classes did not: a suite run wrote ~50 synthetic
records (closed-port and local-receiver deliveries) into the real
data/webhook_outcomes.jsonl and once fired the 512 KiB prune, which
kept the newest 1,000 records and dropped ~1,900 — including
whatever genuine operator history had accumulated.

Fix: the six dispatch-path modules now patch webhook_alerts.DATA_DIR
to a temp dir for the whole module (setUpModule) and wait for the
temp history to go quiet in tearDownModule before lifting the patch,
because notify_* dispatches on a daemon thread and a hanging
endpoint can still be inside its 5s timeout when the last test
returns. This file proves the invariant:

- dispatching with DATA_DIR patched to a temp dir records into the
  temp history and leaves the real history file byte-identical;
- every dispatch-path module carries the module-level patch
  (source pins, so a later edit that drops the patch fails here).

This file itself carries NO module-level DATA_DIR patch, so
webhook_alerts.history_path() resolves to the real tree file and
the byte-identity assertion means what it says. No route, panel,
digest or doctor behaviour changes — test-only fix.
"""
import tempfile
import threading
import time
import unittest
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import webhook_alerts
from patterns import Direction, Pattern, PatternType

ROOT = Path(__file__).resolve().parents[1]

# Every module that dispatches a webhook (calls _deliver,
# _deliver_result, run_webhook_test or a notify_* with a URL) and
# therefore must carry the module-level DATA_DIR patch.
DISPATCH_MODULES = (
    "test_v25142_fe1.py",
    "test_v25143_bundle_a.py",
    "test_v25144_bundle_a.py",
    "test_v25146_bundle_a.py",
    "test_v25150_bundle_d.py",
    "test_v25151_bundle_a.py",
)


def _pattern():
    p = Pattern(name="EMA Trend Pullback", ptype=PatternType.CHART,
                direction=Direction.BULLISH, confidence=88.4,
                timeframe="M15", timestamp=datetime.now(timezone.utc),
                entry=2400.50, stop_loss=2395.25, take_profit=2410.75,
                notes="probe")
    p._grade = "A"
    return p


class _Receiver:
    def __init__(self):
        self.bodies = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                outer.bodies.append(self.rfile.read(length))
                self.send_response(200)
                self.end_headers()

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/hook/SECRET"

    def wait_for(self, count, timeout=5.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if len(self.bodies) >= count:
                return True
            time.sleep(0.02)
        return False

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class RealHistoryUntouchedTests(unittest.TestCase):
    def test_dispatch_with_patched_data_dir_leaves_real_history(self):
        real = webhook_alerts.history_path()
        before = real.read_bytes() if real.exists() else None
        receiver = _Receiver()
        try:
            with tempfile.TemporaryDirectory() as folder:
                data_dir = Path(folder)
                history = data_dir / webhook_alerts.HISTORY_FILENAME
                with patch.object(webhook_alerts, "DATA_DIR", data_dir):
                    # Synchronous failed delivery (closed port).
                    webhook_alerts._deliver(
                        "http://127.0.0.1:9/hook/SECRET",
                        {"event": "setup_admitted"})
                    # Synchronous delivered ping via the receiver.
                    delivered, _error, _host = (
                        webhook_alerts._deliver_result(
                            receiver.url, {"event": "webhook_test"}))
                    self.assertTrue(delivered)
                    # Fire-and-forget notify on a daemon thread:
                    # wait for the POST, then for the record the
                    # delivery thread writes right after it.
                    self.assertTrue(webhook_alerts.notify_setup_admitted(
                        _pattern(), "XAUUSD", 7, receiver.url))
                    self.assertTrue(receiver.wait_for(2))
                    deadline = time.monotonic() + 6.0
                    while time.monotonic() < deadline:
                        records = webhook_alerts.read_history(
                            history)["records"]
                        if len(records) >= 3:
                            break
                        time.sleep(0.02)
                records = webhook_alerts.read_history(history)["records"]
                self.assertEqual(len(records), 3)
                self.assertEqual(
                    [r["outcome"] for r in records],
                    ["failed", "delivered", "delivered"])
        finally:
            receiver.close()
        after = real.read_bytes() if real.exists() else None
        self.assertEqual(before, after)


class DispatchPatchPinTests(unittest.TestCase):
    def test_every_dispatch_module_patches_data_dir(self):
        for name in DISPATCH_MODULES:
            with self.subTest(module=name):
                source = (ROOT / "tests" / name).read_text(
                    encoding="utf-8")
                self.assertIn("def setUpModule", source)
                self.assertIn('webhook_alerts, "DATA_DIR"', source)
                self.assertIn("def tearDownModule", source)


if __name__ == "__main__":
    unittest.main()
