"""v2.5.151 Bundle B — alert-history lite + toggle visibility.

Dispatch-time outcome JSONL (data/webhook_outcomes.jsonl):
timestamp, event, outcome, host only, error type / reason class,
process label (scanner / web). Failures are recorded independent
of the 300 s rate-limited WARN; toggle-skipped and
throttle-suppressed dispatches are counted honestly; the write is
best-effort and never fails delivery; the file is bounded by a
size-triggered prune (newest records, 90-day age bound). No
schema bump, routes stay 35: the doctor tails the file, the
digest counts it in its period, and the dashboard webhook block
reads the web app's env-only self-report from the existing
/api/system/status route with honest scope labelling.

Secret-leak probes throughout: token-in-path, userinfo and
query-secret URLs must leave no secret in the history file, the
doctor line, the digest, or the dashboard status payload.
"""
import json
import os
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import digest_cli
import doctor_cli
import webhook_alerts

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = {"event": "cycle_recovered", "version": 1, "symbol": "XAUUSD"}


class _Receiver:
    def __init__(self):
        self.hits = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                outer.hits.append(self.rfile.read(length))
                self.send_response(200)
                self.end_headers()

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def tearDownModule():
    # v2.5.164 Bundle A — safety net, same deterministic wait as the
    # six module-patched dispatch modules: join every live
    # webhook-alert delivery thread before the module ends. This
    # module patches DATA_DIR per test (not per module) and has no
    # hanging endpoint, so its notifies are waited for inside the
    # tests; the join only guards against a future straggler
    # recording into the real file after a per-test patch lifts.
    # The shared 8s deadline is comfortably past the 5s delivery
    # timeout.
    deadline = time.monotonic() + 8.0
    for thread in threading.enumerate():
        if thread.name == "webhook-alert":
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            thread.join(timeout=remaining)


class HistoryTestCase(unittest.TestCase):
    """Every test records into a temp data dir, never the tree."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data_dir = Path(self.tmp.name)
        patcher = patch.object(webhook_alerts, "DATA_DIR", self.data_dir)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.history = self.data_dir / webhook_alerts.HISTORY_FILENAME

    def records(self):
        return webhook_alerts.read_history(self.history)["records"]

    def wait_records(self, count, timeout=5.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if len(self.records()) >= count:
                return self.records()
            time.sleep(0.02)
        return self.records()


class RecordReadTests(HistoryTestCase):
    def test_record_roundtrip_exact_fields(self):
        now = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
        self.assertTrue(webhook_alerts.record_outcome(
            "setup_admitted", "delivered", "hooks.example.com",
            process="scanner", now=now))
        (record,) = self.records()
        self.assertEqual(record, {
            "ts_utc": now.isoformat(), "event": "setup_admitted",
            "outcome": "delivered", "host": "hooks.example.com",
            "process": "scanner", "error": None, "reason": None})
        raw = json.loads(self.history.read_text().strip())
        self.assertEqual(set(raw), set(record))

    def test_unknown_outcome_and_unsafe_fields_never_persist(self):
        self.assertFalse(webhook_alerts.record_outcome(
            "setup_admitted", "exploded", "hooks.example.com"))
        self.assertFalse(self.history.exists())
        webhook_alerts.record_outcome(
            "https://hooks.example.com/SECRET", "failed",
            "user:pass@hooks.example.com/SECRET?token=SECRET",
            process="bogus", error="boom SECRET",
            reason="because SECRET")
        (record,) = self.records()
        self.assertEqual(record["event"], "webhook")
        self.assertEqual(record["host"], "<invalid-host>")
        self.assertEqual(record["process"], "scanner")
        self.assertIsNone(record["error"])
        self.assertIsNone(record["reason"])
        self.assertNotIn("SECRET", self.history.read_text())

    def test_missing_and_empty_history_are_honest(self):
        read = webhook_alerts.read_history(self.history)
        # "truncated" added v2.5.152 Bundle A (bounded tail read).
        self.assertEqual(read, {"exists": False, "records": [],
                                "corrupt": 0, "truncated": False})
        self.assertFalse(self.history.exists())  # read creates nothing
        self.history.write_text("")
        read = webhook_alerts.read_history(self.history)
        self.assertTrue(read["exists"])
        self.assertEqual(read["records"], [])
        summary = webhook_alerts.history_summary(self.history)
        self.assertEqual(summary["total"], 0)
        self.assertIsNone(summary["last"])

    def test_corrupt_lines_counted_valid_records_kept(self):
        webhook_alerts.record_outcome("cycle_recovered", "delivered",
                                      "hooks.example.com")
        with self.history.open("a") as handle:
            handle.write("not json\n\n{\"event\": \"x\"}\n")
            handle.write(json.dumps({
                "ts_utc": "2026-12-11T00:00:00+00:00",
                "event": "cycle_recovered", "outcome": "failed",
                "host": "hooks.example.com/SECRET", "process": "web",
                "error": None, "reason": None}) + "\n")
        webhook_alerts.record_outcome("cycle_withheld", "failed",
                                      "hooks.example.com", process="web",
                                      error="URLError")
        read = webhook_alerts.read_history(self.history)
        self.assertEqual(len(read["records"]), 2)
        self.assertEqual(read["corrupt"], 3)
        summary = webhook_alerts.history_summary(self.history)
        self.assertEqual(summary["by_outcome"]["delivered"], 1)
        self.assertEqual(summary["by_outcome"]["failed"], 1)
        self.assertEqual(summary["by_process"], {"scanner": 1, "web": 1})
        self.assertEqual(summary["corrupt"], 3)
        self.assertNotIn("SECRET", json.dumps(summary))


class DeliveryRecordingTests(HistoryTestCase):
    def test_delivered_token_path_and_query_secret_never_recorded(self):
        receiver = _Receiver()
        self.addCleanup(receiver.close)
        url = receiver.url + "/hook/SECRETTOKEN?key=QUERYSECRET"
        self.assertTrue(webhook_alerts._deliver(url, PAYLOAD,
                                                process="web"))
        (record,) = self.records()
        self.assertEqual(record["outcome"], "delivered")
        self.assertEqual(record["host"], "127.0.0.1")
        self.assertEqual(record["process"], "web")
        text = self.history.read_text()
        self.assertNotIn("SECRETTOKEN", text)
        self.assertNotIn("QUERYSECRET", text)

    def test_userinfo_url_failure_records_no_credentials(self):
        url = "http://user:SECRETpass@127.0.0.1:9/hook/SECRETTOKEN"
        self.assertFalse(webhook_alerts._deliver(url, PAYLOAD))
        (record,) = self.records()
        self.assertEqual(record["outcome"], "failed")
        self.assertEqual(record["host"], "127.0.0.1")
        self.assertEqual(record["reason"], "not_deliverable")
        self.assertEqual(record["error"], "ValueError")
        text = self.history.read_text()
        self.assertNotIn("SECRETpass", text)
        self.assertNotIn("SECRETTOKEN", text)
        self.assertNotIn("user", text)

    def test_failures_recorded_independent_of_rate_limiter(self):
        url = "http://127.0.0.1:9/hook/SECRETTOKEN"
        for _ in range(3):
            self.assertFalse(webhook_alerts._deliver(url, PAYLOAD))
        records = self.records()
        self.assertEqual(len(records), 3)
        self.assertTrue(all(r["outcome"] == "failed" for r in records))
        self.assertNotIn("SECRETTOKEN", self.history.read_text())

    def test_history_write_failure_never_fails_delivery(self):
        receiver = _Receiver()
        self.addCleanup(receiver.close)
        blocker = self.data_dir / "blocker"
        blocker.write_text("a file, not a directory")
        with patch.object(webhook_alerts, "DATA_DIR", blocker):
            self.assertTrue(webhook_alerts._deliver(receiver.url,
                                                    PAYLOAD))
            self.assertFalse(webhook_alerts.record_outcome(
                "cycle_recovered", "delivered", "127.0.0.1"))

    def test_skipped_and_suppressed_counted_honestly(self):
        url = "https://hooks.example.com/SECRETTOKEN"
        self.assertFalse(webhook_alerts.notify_cycle_recovered(
            "c1", "scanner.db", url, events={"setup_admitted"},
            process="web"))
        (record,) = self.records()
        self.assertEqual(
            (record["outcome"], record["reason"], record["process"],
             record["host"]),
            ("skipped", "event_disabled", "web", "hooks.example.com"))
        self.assertNotIn("SECRETTOKEN", self.history.read_text())
        # Throttle-suppressed withheld: prime the throttle, then a
        # second pass inside the window records suppressed.
        with patch.object(webhook_alerts, "_withheld_last_dispatch",
                          time.monotonic()):
            self.assertFalse(webhook_alerts.notify_cycle_withheld(
                2, "scanner.db", url, process="scanner"))
        record = self.records()[-1]
        self.assertEqual(
            (record["event"], record["outcome"], record["reason"],
             record["process"]),
            ("cycle_withheld", "suppressed", "withheld_throttle",
             "scanner"))

    def test_no_url_records_nothing(self):
        self.assertFalse(webhook_alerts.notify_cycle_recovered(
            "c1", "scanner.db", "", process="web"))
        self.assertFalse(webhook_alerts.notify_cycle_withheld(
            1, "scanner.db", "", process="web"))
        self.assertFalse(self.history.exists())

    def test_both_processes_record_via_notify_dispatch(self):
        receiver = _Receiver()
        self.addCleanup(receiver.close)
        self.assertTrue(webhook_alerts.notify_cycle_recovered(
            "c1", "scanner.db", receiver.url, process="web"))
        self.assertTrue(webhook_alerts.notify_cycle_recovered(
            "c2", "super_agent.db", receiver.url, process="scanner"))
        records = self.wait_records(2)
        self.assertEqual(len(records), 2)
        self.assertEqual({r["process"] for r in records},
                         {"web", "scanner"})
        self.assertTrue(all(r["outcome"] == "delivered"
                            for r in records))

    def test_server_call_sites_label_web_process(self):
        server = (ROOT / "server.py").read_text(encoding="utf-8")
        self.assertEqual(server.count('process="web")'), 2)

    def test_webhook_test_ping_is_recorded(self):
        receiver = _Receiver()
        self.addCleanup(receiver.close)
        out = []
        code = webhook_alerts.run_webhook_test(
            receiver.url + "/SECRETTOKEN", out=out.append)
        self.assertEqual(code, 0)
        (record,) = self.records()
        self.assertEqual((record["event"], record["outcome"],
                          record["process"]),
                         ("webhook_test", "delivered", "scanner"))
        self.assertNotIn("SECRETTOKEN", self.history.read_text())


class PruneTests(HistoryTestCase):
    def test_prune_bounds_size_keeps_newest_drops_old_and_corrupt(self):
        now = datetime.now(timezone.utc)
        old = now - timedelta(days=webhook_alerts.HISTORY_MAX_AGE_DAYS + 1)
        with patch.object(webhook_alerts, "HISTORY_MAX_BYTES", 600), \
                patch.object(webhook_alerts, "HISTORY_KEEP_RECORDS", 5):
            webhook_alerts.record_outcome(
                "cycle_recovered", "delivered", "old.example.com",
                now=old)
            with self.history.open("a") as handle:
                handle.write("corrupt line\n")
            for index in range(12):
                webhook_alerts.record_outcome(
                    "cycle_recovered", "delivered",
                    f"h{index}.example.com", now=now)
            records = self.records()
            self.assertLessEqual(len(records), 5)
            self.assertEqual(records[-1]["host"], "h11.example.com")
            self.assertNotIn("old.example.com",
                             [r["host"] for r in records])
            read = webhook_alerts.read_history(self.history)
            self.assertEqual(read["corrupt"], 0)
            # Bounded: after a prune the file is within the cap
            # plus at most one record appended since.
            self.assertLess(self.history.stat().st_size, 600 + 300)


class DoctorDigestTests(HistoryTestCase):
    def test_doctor_missing_history_pass_and_creates_nothing(self):
        line = doctor_cli.check_webhook_history(self.data_dir)
        self.assertEqual(line["status"], doctor_cli.PASS)
        self.assertIn("no webhook_outcomes.jsonl yet", line["detail"])
        self.assertFalse(self.history.exists())

    def test_doctor_tail_counts_latest_and_corrupt_warn(self):
        webhook_alerts.record_outcome("setup_admitted", "delivered",
                                      "hooks.example.com")
        webhook_alerts.record_outcome("cycle_withheld", "failed",
                                      "hooks.example.com", process="web",
                                      error="URLError")
        before = self.history.read_bytes()
        line = doctor_cli.check_webhook_history(self.data_dir)
        self.assertEqual(line["status"], doctor_cli.PASS)
        self.assertIn("2 recorded outcomes", line["detail"])
        self.assertIn("1 delivered, 1 failed", line["detail"])
        self.assertIn("Latest:", line["detail"])
        self.assertIn("cycle_withheld outcome=failed", line["detail"])
        self.assertIn("host: hooks.example.com, web, URLError",
                      line["detail"])
        self.assertEqual(self.history.read_bytes(), before)
        with self.history.open("a") as handle:
            handle.write("garbage SECRET\n")
        line = doctor_cli.check_webhook_history(self.data_dir)
        self.assertEqual(line["status"], doctor_cli.WARN)
        self.assertIn("1 unreadable line(s)", line["detail"])
        self.assertNotIn("SECRET", line["detail"])

    def test_digest_counts_period_and_reports_corrupt(self):
        now = datetime.now(timezone.utc)
        webhook_alerts.record_outcome("cycle_recovered", "delivered",
                                      "hooks.example.com", now=now)
        webhook_alerts.record_outcome(
            "cycle_recovered", "failed", "hooks.example.com",
            process="web", error="URLError",
            now=now - timedelta(days=30))
        with self.history.open("a") as handle:
            handle.write("garbage\n")
        with patch.object(digest_cli, "DATA_DIR", self.data_dir):
            summary = digest_cli.collect(timedelta(days=7), "7d")
        history = summary["webhook_history"]
        self.assertEqual(history["total"], 1)
        self.assertEqual(history["by_outcome"]["delivered"], 1)
        self.assertEqual(history["by_outcome"]["failed"], 0)
        self.assertEqual(history["corrupt"], 1)
        rendered = digest_cli.render_html(summary)
        self.assertIn("Webhook alerts (this period)", rendered)
        self.assertIn("1 webhook dispatch outcomes recorded", rendered)
        self.assertIn("1 unreadable history line(s)", rendered)

    def test_digest_missing_history_is_honest_empty(self):
        with patch.object(digest_cli, "DATA_DIR", self.data_dir):
            summary = digest_cli.collect(timedelta(days=7), "7d")
        self.assertFalse(summary["webhook_history"]["exists"])
        rendered = digest_cli.render_html(summary)
        self.assertIn("No webhook outcome history recorded yet",
                      rendered)


class WebStatusTests(unittest.TestCase):
    def test_off_by_default(self):
        status = webhook_alerts.web_status(env={})
        self.assertEqual(status, {
            "configured": False, "url_set": False, "host": None,
            "enabled_events": list(webhook_alerts.ALL_EVENTS),
            "events_valid": True})

    def test_configured_host_only_and_events(self):
        status = webhook_alerts.web_status(env={
            webhook_alerts.ENV_VAR:
                "https://hooks.example.com/SECRETTOKEN?k=QUERYSECRET",
            webhook_alerts.EVENTS_ENV_VAR: "cycle_recovered"})
        self.assertTrue(status["configured"])
        self.assertEqual(status["host"], "hooks.example.com")
        self.assertEqual(status["enabled_events"], ["cycle_recovered"])
        self.assertNotIn("SECRET", repr(status))

    def test_undeliverable_and_invalid_events_are_honest(self):
        status = webhook_alerts.web_status(env={
            webhook_alerts.ENV_VAR:
                "http://user:SECRETpass@hooks.example.com/hook",
            webhook_alerts.EVENTS_ENV_VAR: "bogus"})
        self.assertFalse(status["configured"])
        self.assertTrue(status["url_set"])
        self.assertIsNone(status["host"])
        self.assertFalse(status["events_valid"])
        self.assertEqual(status["enabled_events"], [])
        self.assertNotIn("SECRET", repr(status))


class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        cls.client = server.app.test_client()

    def test_status_route_carries_webhook_block_routes_now_36(self):
        rules = [r for r in self.server.app.url_map.iter_rules()
                 if r.endpoint != "static"]
        self.assertEqual(len(rules), 36)
        env = {webhook_alerts.ENV_VAR:
               "https://hooks.example.com/SECRETTOKEN",
               webhook_alerts.EVENTS_ENV_VAR: "cycle_withheld"}
        with patch.dict(os.environ, env):
            resp = self.client.get("/api/system/status")
        self.assertEqual(resp.status_code, 200)
        webhook = resp.get_json()["webhook"]
        self.assertTrue(webhook["configured"])
        self.assertEqual(webhook["host"], "hooks.example.com")
        self.assertEqual(webhook["enabled_events"], ["cycle_withheld"])
        self.assertNotIn(b"SECRETTOKEN", resp.data)

    def test_dashboard_block_and_scope_labelling(self):
        html = (ROOT / "dashboard.html").read_text(encoding="utf-8")
        self.assertIn('id="webhook-panel"', html)
        self.assertIn("/static/webhook_status.js", html)
        self.assertIn("/static/webhook_status.css", html)
        self.assertIn("Scanner --webhook-url / --webhook-events flags "
                      "are separate and not shown", html)
        self.assertIn("setup_admitted is scanner-only", html)
        js = (ROOT / "static" / "webhook_status.js").read_text(
            encoding="utf-8")
        self.assertIn("/api/system/status", js)
        self.assertIn("textContent", js)
        self.assertNotIn("innerHTML", js)
        css = (ROOT / "static" / "webhook_status.css").read_text(
            encoding="utf-8")
        self.assertNotRegex(css, r"#[0-9a-fA-F]{3,8}\b")


if __name__ == "__main__":
    unittest.main()
