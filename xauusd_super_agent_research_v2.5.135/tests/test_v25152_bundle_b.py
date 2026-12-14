"""v2.5.152 Bundle B — outcome visibility (audit §5a, §6).

The recorded webhook outcomes (both processes append to the one
history file) are summarised in the existing /api/system/status
route under webhook.outcomes — scope-labelled scanner_and_web,
against the configuration block's web_process_environment scope —
and rendered by the dashboard panel with counts by outcome,
event and process, the latest record, and corrupt/truncated
stated, never hidden. The summary read is cached keyed by the
file's device+inode+mtime+size with a short TTL against dashboard polling,
and failure-isolated: missing/corrupt/unreadable history is an
honest empty/unavailable summary, never a 500. The digest gains
the doctor's by-event counts, latest-record render and
truncated surfacing. Host only everywhere: no URL, token or
credential in payload, panel or digest. Routes stay 35.
"""
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import digest_cli
import webhook_alerts

ROOT = Path(__file__).resolve().parents[1]


def _record(event="cycle_recovered", outcome="delivered",
            host="hooks.example.com", process="web", error=None,
            reason=None, ts=None):
    return {"ts_utc": (ts or datetime.now(timezone.utc)).isoformat(),
            "event": event, "outcome": outcome, "host": host,
            "process": process, "error": error, "reason": reason}


class OutcomeTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.data_dir = Path(self._tmp.name)
        self.history = self.data_dir / webhook_alerts.HISTORY_FILENAME
        webhook_alerts._outcome_cache.clear()
        self.addCleanup(webhook_alerts._outcome_cache.clear)

    def write(self, *records, extra=""):
        self.history.write_text(
            "".join(json.dumps(r) + "\n" for r in records) + extra,
            encoding="utf-8")

    def append(self, *records):
        with self.history.open("a", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(record) + "\n")


class OutcomeSummaryTests(OutcomeTestCase):
    def test_shape_scope_counts_and_last_host_only(self):
        self.write(
            _record(event="setup_admitted", process="scanner"),
            _record(event="cycle_withheld", outcome="failed",
                    error="URLError"),
            _record(event="cycle_withheld", outcome="suppressed",
                    process="scanner", reason="withheld_throttle"),
            extra="garbage SECRETTOKEN\n")
        summary = webhook_alerts.outcome_summary(self.history)
        self.assertEqual(
            set(summary),
            {"scope", "available", "exists", "total", "by_outcome",
             "by_event", "by_process", "corrupt", "truncated",
             "last"})
        self.assertEqual(summary["scope"], "scanner_and_web")
        self.assertTrue(summary["available"])
        self.assertTrue(summary["exists"])
        self.assertEqual(summary["total"], 3)
        self.assertEqual(summary["by_outcome"],
                         {"delivered": 1, "failed": 1, "skipped": 0,
                          "suppressed": 1})
        # by_event is zero-filled over the known vocabulary.
        self.assertEqual(summary["by_event"],
                         {"setup_admitted": 1, "cycle_withheld": 2,
                          "cycle_recovered": 0, "webhook_test": 0,
                          "webhook": 0})
        self.assertEqual(summary["by_process"],
                         {"scanner": 2, "web": 1})
        self.assertEqual(summary["corrupt"], 1)
        self.assertFalse(summary["truncated"])
        self.assertEqual(
            set(summary["last"]),
            {"ts_utc", "event", "outcome", "host", "process",
             "error", "reason"})
        self.assertEqual(summary["last"]["host"], "hooks.example.com")
        self.assertNotIn("SECRETTOKEN", repr(summary))
        self.assertNotIn("://", repr(summary))

    def test_missing_file_is_honest_empty_then_seen_when_created(self):
        summary = webhook_alerts.outcome_summary(self.history)
        self.assertTrue(summary["available"])
        self.assertFalse(summary["exists"])
        self.assertEqual(summary["total"], 0)
        self.assertIsNone(summary["last"])
        self.assertFalse(self.history.exists())
        self.write(_record())
        summary = webhook_alerts.outcome_summary(self.history)
        self.assertTrue(summary["exists"])
        self.assertEqual(summary["total"], 1)

    def test_corrupt_only_and_directory_are_isolated(self):
        self.write(extra="not json\n{\"planted\": true}\n")
        summary = webhook_alerts.outcome_summary(self.history)
        self.assertTrue(summary["available"])
        self.assertTrue(summary["exists"])
        self.assertEqual(summary["total"], 0)
        self.assertEqual(summary["corrupt"], 2)
        summary = webhook_alerts.outcome_summary(self.data_dir)
        self.assertTrue(summary["available"])
        self.assertEqual(summary["total"], 0)
        self.assertEqual(summary["corrupt"], 1)

    def test_read_failure_is_unavailable_not_zero_claim(self):
        self.write(_record())
        with patch.object(webhook_alerts, "history_summary",
                          side_effect=RuntimeError("boom SECRET")):
            summary = webhook_alerts.outcome_summary(self.history)
        self.assertFalse(summary["available"])
        self.assertEqual(summary["scope"], "scanner_and_web")
        self.assertEqual(summary["total"], 0)
        self.assertIsNone(summary["last"])
        self.assertNotIn("SECRET", repr(summary))

    def test_truncated_tail_read_is_flagged(self):
        self.write(*[_record() for _ in range(20)])
        with patch.object(webhook_alerts, "HISTORY_READ_MAX_BYTES",
                          400):
            summary = webhook_alerts.outcome_summary(self.history)
        self.assertTrue(summary["truncated"])
        self.assertGreaterEqual(summary["corrupt"], 1)
        self.assertLess(summary["total"], 20)
        self.assertGreater(summary["total"], 0)


class OutcomeCacheTests(OutcomeTestCase):
    def test_unchanged_file_is_not_reread_changed_file_is(self):
        self.write(_record())
        real = webhook_alerts.history_summary
        calls = []

        def counting(path=None, since=None):
            calls.append(path)
            return real(path, since=since)

        with patch.object(webhook_alerts, "history_summary", counting):
            first = webhook_alerts.outcome_summary(self.history)
            second = webhook_alerts.outcome_summary(self.history)
            self.assertEqual(len(calls), 1)
            self.assertEqual(first, second)
            self.append(_record(event="cycle_withheld"))
            third = webhook_alerts.outcome_summary(self.history)
            self.assertEqual(len(calls), 2)
            self.assertEqual(third["total"], 2)
            self.assertEqual(third["by_event"]["cycle_withheld"], 1)

    def test_ttl_expiry_rereads_even_when_unchanged(self):
        self.write(_record())
        real = webhook_alerts.history_summary
        calls = []

        def counting(path=None, since=None):
            calls.append(path)
            return real(path, since=since)

        with patch.object(webhook_alerts, "history_summary", counting), \
                patch.object(webhook_alerts,
                             "OUTCOME_CACHE_TTL_SECONDS", 0.0):
            webhook_alerts.outcome_summary(self.history)
            webhook_alerts.outcome_summary(self.history)
        self.assertEqual(len(calls), 2)

    def test_returned_summary_cannot_mutate_the_cache(self):
        self.write(_record())
        first = webhook_alerts.outcome_summary(self.history)
        first["total"] = 999
        first["by_event"]["cycle_recovered"] = 999
        first["last"]["host"] = "mutated.example.com"
        second = webhook_alerts.outcome_summary(self.history)
        self.assertEqual(second["total"], 1)
        self.assertEqual(second["by_event"]["cycle_recovered"], 1)
        self.assertEqual(second["last"]["host"], "hooks.example.com")


class StatusRouteTests(OutcomeTestCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        cls.client = server.app.test_client()

    def get_status(self, env=None):
        with patch.object(webhook_alerts, "DATA_DIR", self.data_dir), \
                patch.dict(os.environ, env or {}):
            return self.client.get("/api/system/status")

    def test_payload_scopes_counts_routes_now_36(self):
        rules = [r for r in self.server.app.url_map.iter_rules()
                 if r.endpoint != "static"]
        self.assertEqual(len(rules), 36)
        self.write(
            _record(event="setup_admitted", process="scanner"),
            _record(event="cycle_recovered", outcome="failed",
                    error="URLError"),
            extra="garbage SECRETTOKEN\n")
        resp = self.get_status(
            {webhook_alerts.ENV_VAR:
             "https://hooks.example.com/SECRETTOKEN?k=QUERYSECRET"})
        self.assertEqual(resp.status_code, 200)
        webhook = resp.get_json()["webhook"]
        # Configuration scope is the web environment only; the
        # outcome scope covers both processes. Both are labelled.
        self.assertEqual(webhook["scope"], "web_process_environment")
        self.assertTrue(webhook["configured"])
        self.assertEqual(webhook["host"], "hooks.example.com")
        outcomes = webhook["outcomes"]
        self.assertEqual(outcomes["scope"], "scanner_and_web")
        self.assertTrue(outcomes["available"])
        self.assertEqual(outcomes["total"], 2)
        self.assertEqual(outcomes["by_event"]["setup_admitted"], 1)
        self.assertEqual(outcomes["by_event"]["cycle_recovered"], 1)
        self.assertEqual(outcomes["by_outcome"]["failed"], 1)
        self.assertEqual(outcomes["by_process"],
                         {"scanner": 1, "web": 1})
        self.assertEqual(outcomes["corrupt"], 1)
        self.assertFalse(outcomes["truncated"])
        self.assertEqual(outcomes["last"]["host"], "hooks.example.com")
        self.assertNotIn(b"SECRETTOKEN", resp.data)
        self.assertNotIn(b"QUERYSECRET", resp.data)

    def test_missing_and_corrupt_history_never_500(self):
        resp = self.get_status()
        self.assertEqual(resp.status_code, 200)
        outcomes = resp.get_json()["webhook"]["outcomes"]
        self.assertTrue(outcomes["available"])
        self.assertFalse(outcomes["exists"])
        self.assertEqual(outcomes["total"], 0)
        self.write(extra="garbage\nmore garbage\n")
        resp = self.get_status()
        self.assertEqual(resp.status_code, 200)
        outcomes = resp.get_json()["webhook"]["outcomes"]
        self.assertEqual(outcomes["total"], 0)
        self.assertEqual(outcomes["corrupt"], 2)

    def test_outcome_failure_isolated_from_configuration(self):
        self.write(_record())
        with patch.object(webhook_alerts, "outcome_summary",
                          side_effect=RuntimeError("boom")):
            resp = self.get_status(
                {webhook_alerts.ENV_VAR: "https://hooks.example.com/x"})
        self.assertEqual(resp.status_code, 200)
        webhook = resp.get_json()["webhook"]
        self.assertTrue(webhook["configured"])
        self.assertFalse(webhook["outcomes"]["available"])
        self.assertEqual(webhook["outcomes"]["scope"],
                         "scanner_and_web")

    def test_configuration_failure_isolated_from_outcomes(self):
        self.write(_record(), _record(event="cycle_withheld"))
        with patch.object(webhook_alerts, "web_status",
                          side_effect=RuntimeError("boom")):
            resp = self.get_status()
        self.assertEqual(resp.status_code, 200)
        webhook = resp.get_json()["webhook"]
        self.assertFalse(webhook["configured"])
        self.assertEqual(webhook["scope"], "web_process_environment")
        self.assertEqual(webhook["outcomes"]["total"], 2)

    def test_dashboard_panel_and_scope_wording(self):
        html = (ROOT / "dashboard.html").read_text(encoding="utf-8")
        self.assertIn('id="webhook-outcomes"', html)
        self.assertIn("Configuration above: web app only", html)
        self.assertIn("Recorded outcomes cover both the scanner "
                      "and the web app", html)
        self.assertIn("setup_admitted is scanner-only", html)
        js = (ROOT / "static" / "webhook_status.js").read_text(
            encoding="utf-8")
        self.assertIn("summariseOutcomes", js)
        self.assertIn("scanner_and_web", js)
        self.assertIn("textContent", js)
        self.assertNotIn("innerHTML", js)


class DigestParityTests(OutcomeTestCase):
    def collect_render(self):
        with patch.object(digest_cli, "DATA_DIR", self.data_dir):
            summary = digest_cli.collect(timedelta(days=7), "7d")
        return summary, digest_cli.render_html(summary)

    def test_by_event_latest_and_corrupt_rendered(self):
        now = datetime.now(timezone.utc)
        self.write(
            _record(event="setup_admitted", process="scanner",
                    ts=now - timedelta(days=30)),
            _record(event="cycle_withheld", outcome="failed",
                    error="URLError", ts=now - timedelta(hours=2)),
            _record(event="cycle_recovered", ts=now),
            extra="garbage SECRETTOKEN\n")
        summary, rendered = self.collect_render()
        self.assertEqual(summary["webhook_history"]["total"], 2)
        # v2.5.154 Bundle C: by_event is zero-filled over the
        # shared vocabulary, as the doctor does.
        self.assertIn("by event: setup_admitted 0, "
                      "cycle_withheld 1, cycle_recovered 1, "
                      "webhook_test 0, webhook 0", rendered)
        self.assertIn("Latest in this period:", rendered)
        self.assertIn("cycle_recovered outcome=delivered", rendered)
        self.assertIn("host: hooks.example.com, web", rendered)
        self.assertIn("1 unreadable history line(s)", rendered)
        self.assertNotIn("SECRETTOKEN", rendered)
        self.assertNotIn("setup_admitted 1", rendered)

    def test_truncated_surfaced_with_counts(self):
        now = datetime.now(timezone.utc)
        self.write(*[_record(ts=now) for _ in range(20)])
        with patch.object(webhook_alerts, "HISTORY_READ_MAX_BYTES",
                          400):
            summary, rendered = self.collect_render()
        self.assertTrue(summary["webhook_history"]["truncated"])
        self.assertIn("newest tail only", rendered)
        # v2.5.154 Bundle C: zero-filled by_event (the tail holds
        # only a few of the 20 records, so the nonzero count is
        # not asserted exactly).
        self.assertIn("by event: setup_admitted 0, "
                      "cycle_withheld 0, cycle_recovered ", rendered)
        self.assertIn("webhook_test 0, webhook 0", rendered)
        self.assertIn("Latest in this period:", rendered)

    def test_truncated_surfaced_when_period_empty(self):
        old = datetime.now(timezone.utc) - timedelta(days=30)
        self.write(*[_record(ts=old) for _ in range(20)])
        with patch.object(webhook_alerts, "HISTORY_READ_MAX_BYTES",
                          400):
            summary, rendered = self.collect_render()
        self.assertEqual(summary["webhook_history"]["total"], 0)
        self.assertIn("No webhook dispatch outcomes recorded "
                      "in this period.", rendered)
        self.assertIn("newest tail only", rendered)


if __name__ == "__main__":
    unittest.main()
