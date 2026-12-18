"""v2.5.146 Bundle A — webhook stretch events (FE1 completion).

Two journal events ride the FE1 sink alongside setup_admitted:

- cycle_withheld: one dispatch per recovery pass that marked >= 1
  cycle recovered_incomplete (the recover_cycles() count), with a
  per-process throttle so a flapping peer cannot spam it;
- cycle_recovered: one dispatch per commit_cycle() transition to
  committed_after_recovery — once per cycle by construction, so
  no dedupe state.

Both are off by default (no URL configured), share the FE1 config
surface (the single --webhook-url / env var — no per-event
toggles), the redirect/scheme discipline, and the daemon-thread
failure isolation. These tests prove the trigger semantics against
both journal stores (trade_ledger.TradeLedger and database), the
payload shapes, the throttle, and that a dead webhook can never
affect the journal itself.
"""
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import database as db
import webhook_alerts
from trade_ledger import TradeLedger

ROOT = Path(__file__).resolve().parents[1]

# v2.5.163 Bundle A — the dispatch path records every outcome in the
# history JSONL under webhook_alerts.DATA_DIR, which defaults to the
# tree's real data/ dir. These tests dispatch to local receivers and
# closed ports, so without this patch a suite run writes synthetic
# records into the real history and can prune genuine operator
# history at the 512 KiB cap (audit L1). The patch stays up for the
# whole module because notify_* dispatches on a daemon thread;
# tearDownModule joins every live webhook-alert delivery thread
# first (v2.5.164 Bundle A), or a straggler (a hanging endpoint
# inside its 5s timeout) would record into the real file after
# the patch lifted.
_TMP_DATA_DIR = None
_DATA_DIR_PATCHER = None


def setUpModule():
    global _TMP_DATA_DIR, _DATA_DIR_PATCHER
    _TMP_DATA_DIR = tempfile.TemporaryDirectory()
    _DATA_DIR_PATCHER = patch.object(
        webhook_alerts, "DATA_DIR", Path(_TMP_DATA_DIR.name))
    _DATA_DIR_PATCHER.start()


def tearDownModule():
    global _TMP_DATA_DIR, _DATA_DIR_PATCHER
    # v2.5.164 Bundle A — deterministic wait: join every live
    # webhook-alert delivery thread before lifting the patch. The
    # old quiet-wait (temp history unchanged for 0.3s) could not
    # distinguish "no more deliveries" from "a delivery still in
    # flight to a hanging endpoint": the delivery times out after
    # 5s, outlives the quiet window, and then records into the
    # real file (audit L1 — one synthetic record escaped during
    # a full baseline run). The shared 8s deadline is comfortably
    # past the 5s delivery timeout.
    deadline = time.monotonic() + 8.0
    for thread in threading.enumerate():
        if thread.name == "webhook-alert":
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            thread.join(timeout=remaining)
    _DATA_DIR_PATCHER.stop()
    _TMP_DATA_DIR.cleanup()


class _Receiver:
    def __init__(self, hang_seconds=0.0):
        self.bodies = []
        self.hang = hang_seconds
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                if outer.hang:
                    time.sleep(outer.hang)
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

    def payloads(self):
        return [json.loads(b) for b in self.bodies]

    def wait_for(self, count, timeout=5.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if len(self.bodies) >= count:
                return True
            time.sleep(0.02)
        return len(self.bodies) >= count

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def _reset_throttle():
    webhook_alerts._withheld_last_dispatch = None


def _backdate(db_file, cycle_id, seconds):
    stamp = datetime.fromtimestamp(
        time.time() - seconds, timezone.utc).isoformat()
    conn = sqlite3.connect(str(db_file))
    conn.execute("UPDATE scan_cycles SET heartbeat_utc=? WHERE cycle_id=?",
                 (stamp, cycle_id))
    conn.commit()
    conn.close()


class PayloadTests(unittest.TestCase):
    def test_withheld_payload_shape(self):
        payload = webhook_alerts.build_cycle_withheld_payload(
            3, "super_agent.db", "XAUUSD")
        self.assertEqual(payload["event"], "cycle_withheld")
        self.assertEqual(payload["version"], 1)
        self.assertEqual(payload["withheld_count"], 3)
        self.assertEqual(payload["store"], "super_agent.db")
        self.assertEqual(payload["symbol"], "XAUUSD")
        self.assertIn("recovered_incomplete", payload["note"])
        self.assertIn("generated_utc", payload)

    def test_recovered_payload_shape(self):
        payload = webhook_alerts.build_cycle_recovered_payload(
            "cyc-9", "scanner.db", "XAUUSD")
        self.assertEqual(payload["event"], "cycle_recovered")
        self.assertEqual(payload["version"], 1)
        self.assertEqual(payload["cycle_id"], "cyc-9")
        self.assertEqual(payload["store"], "scanner.db")
        self.assertIn("committed_after_recovery", payload["note"])


class OffByDefaultTests(unittest.TestCase):
    def setUp(self):
        _reset_throttle()

    def test_no_url_means_no_dispatch(self):
        self.assertFalse(webhook_alerts.notify_cycle_withheld(
            3, "super_agent.db", ""))
        self.assertFalse(webhook_alerts.notify_cycle_withheld(
            3, "super_agent.db", None))
        self.assertFalse(webhook_alerts.notify_cycle_recovered(
            "cyc-1", "super_agent.db", ""))
        self.assertFalse(webhook_alerts.notify_cycle_recovered(
            "cyc-1", "super_agent.db", None))

    def test_zero_withheld_means_no_dispatch(self):
        receiver = _Receiver()
        try:
            self.assertFalse(webhook_alerts.notify_cycle_withheld(
                0, "super_agent.db", receiver.url))
            time.sleep(0.3)
            self.assertEqual(receiver.bodies, [])
        finally:
            receiver.close()

    def test_notify_never_raises_on_garbage(self):
        self.assertFalse(webhook_alerts.notify_cycle_withheld(
            "not-a-number", "super_agent.db", "http://127.0.0.1:9/x"))
        self.assertFalse(webhook_alerts.notify_cycle_withheld(
            None, "super_agent.db", "http://127.0.0.1:9/x"))


class WithheldThrottleTests(unittest.TestCase):
    def setUp(self):
        _reset_throttle()

    def test_fires_once_per_pass_then_throttles(self):
        receiver = _Receiver()
        try:
            self.assertTrue(webhook_alerts.notify_cycle_withheld(
                2, "super_agent.db", receiver.url, symbol="XAUUSD"))
            self.assertTrue(receiver.wait_for(1))
            payload = receiver.payloads()[0]
            self.assertEqual(payload["event"], "cycle_withheld")
            self.assertEqual(payload["withheld_count"], 2)
            # A second pass inside the throttle window is suppressed.
            self.assertFalse(webhook_alerts.notify_cycle_withheld(
                5, "super_agent.db", receiver.url, symbol="XAUUSD"))
            time.sleep(0.3)
            self.assertEqual(len(receiver.bodies), 1)
            # Once the window has passed, a new pass alerts again.
            _reset_throttle()
            self.assertTrue(webhook_alerts.notify_cycle_withheld(
                5, "super_agent.db", receiver.url, symbol="XAUUSD"))
            self.assertTrue(receiver.wait_for(2))
            self.assertEqual(receiver.payloads()[1]["withheld_count"], 5)
        finally:
            receiver.close()

    def test_first_dispatch_not_suppressed_on_fresh_boot(self):
        # Regression (first CI run): the throttle sentinel used to
        # be 0.0, and time.monotonic() counts from boot — so on a
        # machine up for less than WITHHELD_THROTTLE_SECONDS the
        # first dispatch of the process was wrongly suppressed.
        receiver = _Receiver()
        try:
            with patch.object(webhook_alerts.time, "monotonic",
                              return_value=10.0):
                self.assertTrue(webhook_alerts.notify_cycle_withheld(
                    1, "super_agent.db", receiver.url))
            self.assertTrue(receiver.wait_for(1))
        finally:
            receiver.close()

    def test_throttle_suppression_is_logged_rate_limited(self):
        receiver = _Receiver()
        try:
            self.assertTrue(webhook_alerts.notify_cycle_withheld(
                1, "super_agent.db", receiver.url))
            self.assertTrue(receiver.wait_for(1))
            keys = []
            with patch.object(
                    webhook_alerts, "warn_rate_limited",
                    lambda key, msg, **kw: keys.append(key)):
                self.assertFalse(webhook_alerts.notify_cycle_withheld(
                    1, "super_agent.db", receiver.url))
            self.assertEqual(keys, ["webhook-cycle-withheld-throttle"])
        finally:
            receiver.close()


class LedgerTriggerTests(unittest.TestCase):
    """The scanner's exact sequence against a real TradeLedger:
    recover -> notify withheld; commit -> on the transition string
    only, notify recovered; repeat commit -> no second event."""

    def setUp(self):
        _reset_throttle()

    def test_withheld_then_recovered_pair_fires_once_each(self):
        receiver = _Receiver()
        try:
            with tempfile.TemporaryDirectory() as folder:
                ledger_file = Path(folder) / "super_agent.db"
                ledger = TradeLedger(str(ledger_file))
                try:
                    ledger.begin_cycle("cyc-1", 1, owner="other-process")
                    _backdate(ledger_file, "cyc-1", 400)  # lease lapsed
                    withheld = ledger.recover_cycles()
                    self.assertEqual(withheld, 1)
                    self.assertTrue(webhook_alerts.notify_cycle_withheld(
                        withheld, ledger_file.name, receiver.url,
                        symbol="XAUUSD"))
                    result = ledger.commit_cycle("cyc-1")
                    self.assertEqual(result, "committed_after_recovery")
                    if result == "committed_after_recovery":
                        self.assertTrue(
                            webhook_alerts.notify_cycle_recovered(
                                "cyc-1", ledger_file.name, receiver.url,
                                symbol="XAUUSD"))
                    # A repeat commit reports already_committed: the
                    # call-site condition is false, no second event.
                    self.assertEqual(ledger.commit_cycle("cyc-1"),
                                     "already_committed")
                    self.assertTrue(receiver.wait_for(2))
                    time.sleep(0.3)
                    events = [p["event"] for p in receiver.payloads()]
                    # v2.5.155 Bundle B: the same L1 race Bundle A
                    # fixed for the sibling test — the two
                    # deliveries race on the receiver's threads,
                    # the withheld notify dispatches on a delivery
                    # thread, so the recovered POST can land
                    # first. Both events firing exactly once each
                    # is the contract; their arrival order is not,
                    # so the recovered payload is picked by event,
                    # not by position.
                    self.assertCountEqual(
                        events, ["cycle_withheld", "cycle_recovered"])
                    recovered = [p for p in receiver.payloads()
                               if p["event"] == "cycle_recovered"][0]
                    self.assertEqual(recovered["cycle_id"], "cyc-1")
                    self.assertEqual(recovered["store"], "super_agent.db")
                finally:
                    ledger.close()
        finally:
            receiver.close()

    def test_plain_commit_and_empty_recovery_fire_nothing(self):
        receiver = _Receiver()
        try:
            with tempfile.TemporaryDirectory() as folder:
                ledger_file = Path(folder) / "super_agent.db"
                ledger = TradeLedger(str(ledger_file))
                try:
                    self.assertEqual(ledger.recover_cycles(), 0)
                    self.assertFalse(webhook_alerts.notify_cycle_withheld(
                        0, ledger_file.name, receiver.url))
                    ledger.begin_cycle("plain", 1)
                    result = ledger.commit_cycle("plain")
                    self.assertEqual(result, "committed")
                    if result == "committed_after_recovery":
                        webhook_alerts.notify_cycle_recovered(
                            "plain", ledger_file.name, receiver.url)
                    time.sleep(0.3)
                    self.assertEqual(receiver.bodies, [])
                finally:
                    ledger.close()
        finally:
            receiver.close()

    def test_dead_webhook_never_affects_the_journal(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger_file = Path(folder) / "super_agent.db"
            ledger = TradeLedger(str(ledger_file))
            try:
                ledger.begin_cycle("cyc-2", 1, owner="other-process")
                _backdate(ledger_file, "cyc-2", 400)
                self.assertEqual(ledger.recover_cycles(), 1)
                # Closed port: dispatch is fire-and-forget; the
                # journal operations complete exactly as without it.
                self.assertTrue(webhook_alerts.notify_cycle_withheld(
                    1, ledger_file.name, "http://127.0.0.1:9/hook"))
                self.assertEqual(ledger.commit_cycle("cyc-2"),
                                 "committed_after_recovery")
                self.assertTrue(webhook_alerts.notify_cycle_recovered(
                    "cyc-2", ledger_file.name, "http://127.0.0.1:9/hook"))
                self.assertEqual(ledger.cycle_state("cyc-2"),
                                 "committed_after_recovery")
            finally:
                ledger.close()


class DatabaseTriggerTests(unittest.TestCase):
    """The web server's store (database.py) drives the same events
    through the same notify functions."""

    def setUp(self):
        _reset_throttle()

    def _db(self, folder):
        patchers = [patch.object(db, "DB_PATH", Path(folder) / "scanner.db"),
                    patch.object(db, "DATA_DIR", Path(folder))]
        for p in patchers:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in patchers])
        db.init_db()

    def test_server_store_pair_fires_once_each(self):
        receiver = _Receiver()
        try:
            with tempfile.TemporaryDirectory() as folder:
                self._db(folder)
                db.begin_cycle("srv-1", 1, owner="other-process")
                _backdate(Path(folder) / "scanner.db", "srv-1", 400)
                withheld = db.recover_cycles()
                self.assertEqual(withheld, 1)
                self.assertTrue(webhook_alerts.notify_cycle_withheld(
                    withheld, "scanner.db", receiver.url))
                result = db.commit_cycle("srv-1")
                self.assertEqual(result, "committed_after_recovery")
                if result == "committed_after_recovery":
                    self.assertTrue(webhook_alerts.notify_cycle_recovered(
                        "srv-1", "scanner.db", receiver.url))
                self.assertTrue(receiver.wait_for(2))
                events = [p["event"] for p in receiver.payloads()]
                # v2.5.155 Bundle A (audit L1): the two deliveries
                # race on the receiver's threads — the withheld
                # notify dispatches on a delivery thread, so the
                # recovered POST can land first. Both events
                # firing exactly once each is the contract; their
                # arrival order is not.
                self.assertCountEqual(
                    events, ["cycle_withheld", "cycle_recovered"])
        finally:
            receiver.close()


class FailureIsolationTests(unittest.TestCase):
    def setUp(self):
        _reset_throttle()

    def test_deliver_with_cycle_payloads_never_raises(self):
        webhook_alerts._deliver(
            "http://127.0.0.1:9/hook/SECRET",
            webhook_alerts.build_cycle_withheld_payload(2, "x.db"))
        webhook_alerts._deliver(
            "http://127.0.0.1:9/hook/SECRET",
            webhook_alerts.build_cycle_recovered_payload("c1", "x.db"))

    def test_hanging_endpoint_never_delays_the_caller(self):
        receiver = _Receiver(hang_seconds=30.0)
        try:
            started = time.time()
            self.assertTrue(webhook_alerts.notify_cycle_recovered(
                "cyc-3", "super_agent.db", receiver.url))
            self.assertLess(time.time() - started, 2.0)
            started = time.time()
            self.assertTrue(webhook_alerts.notify_cycle_withheld(
                1, "super_agent.db", receiver.url))
            self.assertLess(time.time() - started, 2.0)
        finally:
            receiver.close()


class WiringPinTests(unittest.TestCase):
    """Both call sites in each host capture the journal outcomes and
    hand them to the notify functions (source pins — the hosts
    themselves need MT5/a runtime lease to execute)."""

    def test_scanner_wiring(self):
        src = (ROOT / "scanner.py").read_text(encoding="utf-8")
        self.assertIn("commit_result = self.ledger.commit_cycle(cycle_id)",
                      src)
        self.assertIn('commit_result == "committed_after_recovery"', src)
        self.assertIn("notify_cycle_withheld(", src)
        self.assertIn("notify_cycle_recovered(", src)
        self.assertIn("recovered = self.ledger.recover_cycles()", src)

    def test_server_wiring(self):
        src = (ROOT / "server.py").read_text(encoding="utf-8")
        self.assertIn("commit_result = commit_cycle(cycle_id)", src)
        self.assertIn('commit_result == "committed_after_recovery"', src)
        self.assertIn("notify_cycle_withheld(", src)
        self.assertIn("notify_cycle_recovered(", src)
        self.assertIn("recovered = recover_cycles()", src)

    def test_no_new_config_surface(self):
        # v2.5.146: one URL config, no per-event toggles. Superseded
        # deliberately by v2.5.150 Bundle D, which added exactly one
        # events key (default all-on) — pin the surface at that.
        import re
        src = (ROOT / "scanner.py").read_text(encoding="utf-8")
        keys = set(re.findall(r'"(alert_webhook_\w+)"', src))
        self.assertEqual(keys, {"alert_webhook_url",
                                "alert_webhook_events"})


class DocsTests(unittest.TestCase):
    def test_docs_catalogue_lists_all_three_events(self):
        docs = (ROOT / "DOCS.html").read_text(encoding="utf-8")
        section = docs[docs.index('id="webhooks"'):]
        section = section[:section.index("</section>")]
        for event in ("setup_admitted", "cycle_withheld",
                      "cycle_recovered"):
            self.assertIn(event, section)
        self.assertIn("withheld_count", section)
        self.assertIn("cycle_id", section)
        self.assertIn("no cross-instance dedupe", section)
        self.assertIn("committed_after_recovery", section)


if __name__ == "__main__":
    unittest.main()
