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

v2.5.164 Bundle A — that quiet-wait leaked: a delivery to a
hanging endpoint times out after 5s, outlives the 0.3s quiet
window, and records into the real file once the patch lifts
(audit L1 — one synthetic record escaped during a full baseline
run). The six modules now join every live webhook-alert thread
in tearDownModule before lifting the patch, and this file proves
the hang shape too: notify to a hanging receiver, close the
receiver only after the delivery thread has connected, join the
delivery thread, lift the patch, and assert the record landed
in the temp history while the real file is byte-identical.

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

# Modules that patch DATA_DIR per test instead of per module, but
# must still join live webhook-alert threads in tearDownModule so
# a straggler cannot record into the real file after a per-test
# patch lifts (v2.5.164 Bundle A).
JOIN_ONLY_MODULES = (
    "test_v25151_bundle_b.py",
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


class _QuietServer(ThreadingHTTPServer):
    """A test server that never prints a traceback for a client
    that went away mid-request (a hanging handler that wakes
    after the client timed out would otherwise print a
    BrokenPipeError via handle_error)."""

    def handle_error(self, request, client_address):
        pass


class _HangReceiver:
    """A receiver whose handler sleeps before responding.

    ``connected`` fires as soon as the handler starts: the
    delivery thread has connected and is inside the hang, so
    closing the receiver now forces the deterministic slow path
    — the delivery times out after 5s instead of failing
    instantly with URLError.
    """

    def __init__(self, hang_seconds=30.0):
        self.bodies = []
        self.connected = threading.Event()
        self.hang = hang_seconds
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                outer.connected.set()
                time.sleep(outer.hang)
                length = int(self.headers.get("Content-Length") or 0)
                outer.bodies.append(self.rfile.read(length))
                self.send_response(200)
                self.end_headers()

            def log_message(self, *args):
                pass

        self.server = _QuietServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/hook/SECRET"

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

    def test_hang_delivery_records_into_temp_history_not_real(self):
        # v2.5.164 Bundle A — the v2.5.163 quiet-wait leaked
        # exactly this shape: a delivery to a hanging endpoint
        # times out after 5s, outlives the 0.3s quiet window, and
        # records into the real file once the patch lifts. The
        # fix joins live webhook-alert threads before lifting
        # the patch; this test forces the slow path (the receiver
        # is closed only after the delivery thread has connected
        # and the handler is inside its hang sleep) and asserts
        # the record lands in the temp history while the real
        # file is byte-identical.
        real = webhook_alerts.history_path()
        before = real.read_bytes() if real.exists() else None
        receiver = _HangReceiver()
        try:
            with tempfile.TemporaryDirectory() as folder:
                data_dir = Path(folder)
                history = data_dir / webhook_alerts.HISTORY_FILENAME
                with patch.object(webhook_alerts, "DATA_DIR", data_dir):
                    self.assertTrue(webhook_alerts.notify_setup_admitted(
                        _pattern(), "XAUUSD", 11, receiver.url))
                    self.assertTrue(receiver.connected.wait(timeout=5.0))
                    receiver.close()
                    # The deterministic join the six modules now
                    # do in tearDownModule: wait out the 5s
                    # delivery timeout before lifting the patch.
                    deadline = time.monotonic() + 8.0
                    for thread in threading.enumerate():
                        if thread.name == "webhook-alert":
                            remaining = deadline - time.monotonic()
                            if remaining > 0:
                                thread.join(timeout=remaining)
                    self.assertFalse(any(
                        t.name == "webhook-alert"
                        for t in threading.enumerate()))
                records = webhook_alerts.read_history(history)["records"]
                self.assertEqual(len(records), 1)
                self.assertEqual(records[0]["outcome"], "failed")
                self.assertEqual(records[0]["error"], "TimeoutError")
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
                # v2.5.164 Bundle A: the tearDownModule must join
                # live webhook-alert threads (deterministic wait),
                # not the old quiet-wait on the temp history size.
                self.assertIn('thread.name == "webhook-alert"', source)
                self.assertIn("thread.join(", source)
                self.assertNotIn("quiet_since", source)

    def test_join_only_modules_join_delivery_threads(self):
        for name in JOIN_ONLY_MODULES:
            with self.subTest(module=name):
                source = (ROOT / "tests" / name).read_text(
                    encoding="utf-8")
                self.assertIn("def tearDownModule", source)
                self.assertIn('thread.name == "webhook-alert"', source)
                self.assertIn("thread.join(", source)


if __name__ == "__main__":
    unittest.main()
