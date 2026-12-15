"""v2.5.153 Bundle B — outcome-history read API + panel list (audit §6 B, F2).

- Bounded GET /api/webhook/outcomes reuses read_history — the same
  field whitelist, vocabularies and length caps as the summary —
  host-only, limit <= 100, newest-first, corrupt/truncated
  disclosed, failure-isolated. Routes 35 -> 36; the five older
  route-count assertions (v2.5.150 Bundle C, v2.5.151 Bundles B/C,
  v2.5.152 Bundles B/C) were updated to 36 in place, since the
  count is a current-state assertion the new route legitimately
  moves.
- The dashboard "recent outcomes" list renders it (host-only,
  scope-labelled "scanner + web, newest first"), with the same
  validation discipline as the summary: a malformed payload or a
  single bad record makes the list unavailable, never partial.
"""
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import webhook_alerts

ROOT = Path(__file__).resolve().parents[1]
TMP = str(Path.home() / "workspace" / ".tmp-v25153" / "work")


def setUpModule():
    Path(TMP).mkdir(parents=True, exist_ok=True)


def _record(event="cycle_recovered", outcome="delivered",
            host="hooks.example.com", process="web", error=None,
            reason=None, ts=None):
    return {"ts_utc": (ts or datetime.now(timezone.utc)).isoformat(),
            "event": event, "outcome": outcome, "host": host,
            "process": process, "error": error, "reason": reason}


class HistoryCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=TMP)
        self.addCleanup(self._tmp.cleanup)
        self.data_dir = Path(self._tmp.name)
        self.history = self.data_dir / webhook_alerts.HISTORY_FILENAME
        webhook_alerts._outcome_cache.clear()
        self.addCleanup(webhook_alerts._outcome_cache.clear)

    def write(self, *records, extra=""):
        self.history.write_text(
            "".join(json.dumps(r, sort_keys=True) + "\n"
                    for r in records) + extra,
            encoding="utf-8")


class RecentOutcomesTests(HistoryCase):
    def test_shape_scope_newest_first_and_counts(self):
        first = _record(event="setup_admitted", process="scanner",
                        ts=datetime(2026, 12, 12, 1, 0, 0,
                                    tzinfo=timezone.utc))
        second = _record(event="cycle_withheld", outcome="failed",
                         error="URLError",
                         ts=datetime(2026, 12, 12, 2, 0, 0,
                                     tzinfo=timezone.utc))
        third = _record(event="cycle_recovered", outcome="suppressed",
                        process="scanner", reason="withheld_throttle",
                        ts=datetime(2026, 12, 12, 3, 0, 0,
                                    tzinfo=timezone.utc))
        self.write(first, second, third, extra="garbage SECRETTOKEN\n")
        payload = webhook_alerts.recent_outcomes(self.history)
        # v2.5.154 Bundle B: the payload echoes the event filter
        # (None when unfiltered). v2.5.155 Bundle B: it also
        # echoes the window filter and its bound (both None when
        # unwindowed).
        self.assertEqual(
            set(payload),
            {"scope", "available", "exists", "records", "count",
             "total", "corrupt", "truncated", "limit", "offset",
             "event", "window", "since_utc"})
        self.assertIsNone(payload["event"])
        self.assertIsNone(payload["window"])
        self.assertIsNone(payload["since_utc"])
        self.assertEqual(payload["scope"], "scanner_and_web")
        self.assertTrue(payload["available"])
        self.assertTrue(payload["exists"])
        self.assertEqual(payload["total"], 3)
        self.assertEqual(payload["count"], 3)
        self.assertEqual(payload["limit"], 20)
        self.assertEqual(payload["corrupt"], 1)
        self.assertFalse(payload["truncated"])
        # Newest first: the file's last record comes first.
        self.assertEqual([r["event"] for r in payload["records"]],
                         ["cycle_recovered", "cycle_withheld",
                          "setup_admitted"])
        self.assertEqual(
            set(payload["records"][0]),
            {"ts_utc", "event", "outcome", "host", "process",
             "error", "reason"})
        self.assertNotIn("SECRETTOKEN", repr(payload))
        self.assertNotIn("://", repr(payload))

    def test_default_limit_20_and_explicit_limit(self):
        self.write(*[_record() for _ in range(25)])
        payload = webhook_alerts.recent_outcomes(self.history)
        self.assertEqual(payload["limit"], 20)
        self.assertEqual(payload["count"], 20)
        self.assertEqual(payload["total"], 25)
        payload = webhook_alerts.recent_outcomes(self.history, limit=5)
        self.assertEqual(payload["limit"], 5)
        self.assertEqual(payload["count"], 5)
        self.assertEqual(payload["total"], 25)

    def test_limit_clamped_to_100_and_to_at_least_1(self):
        self.write(*[_record() for _ in range(105)])
        payload = webhook_alerts.recent_outcomes(self.history,
                                                 limit=500)
        self.assertEqual(payload["limit"], 100)
        self.assertEqual(payload["count"], 100)
        self.assertEqual(payload["total"], 105)
        payload = webhook_alerts.recent_outcomes(self.history, limit=0)
        self.assertEqual(payload["limit"], 1)
        self.assertEqual(payload["count"], 1)
        payload = webhook_alerts.recent_outcomes(self.history,
                                                 limit="bogus")
        self.assertEqual(payload["limit"], 20)

    def test_missing_file_is_honest_empty(self):
        payload = webhook_alerts.recent_outcomes(self.history)
        self.assertTrue(payload["available"])
        self.assertFalse(payload["exists"])
        self.assertEqual(payload["records"], [])
        self.assertEqual(payload["count"], 0)
        self.assertEqual(payload["total"], 0)
        self.assertFalse(self.history.exists())

    def test_corrupt_and_truncated_disclosed(self):
        self.write(*[_record() for _ in range(20)])
        with patch.object(webhook_alerts, "HISTORY_READ_MAX_BYTES",
                          400):
            payload = webhook_alerts.recent_outcomes(self.history)
        self.assertTrue(payload["truncated"])
        self.assertGreaterEqual(payload["corrupt"], 1)
        self.assertLess(payload["total"], 20)
        self.assertGreater(payload["total"], 0)
        self.assertEqual(payload["count"], payload["total"])

    def test_read_failure_is_unavailable_not_zero_claim(self):
        self.write(_record())
        with patch.object(webhook_alerts, "read_history",
                          side_effect=RuntimeError("boom SECRET")):
            payload = webhook_alerts.recent_outcomes(self.history)
        self.assertFalse(payload["available"])
        self.assertEqual(payload["scope"], "scanner_and_web")
        self.assertEqual(payload["records"], [])
        self.assertEqual(payload["total"], 0)
        self.assertNotIn("SECRET", repr(payload))


class OutcomesRouteTests(HistoryCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        cls.client = server.app.test_client()

    def get_outcomes(self, query=""):
        with patch.object(webhook_alerts, "DATA_DIR", self.data_dir):
            return self.client.get(f"/api/webhook/outcomes{query}")

    def test_route_count_now_36(self):
        rules = [r for r in self.server.app.url_map.iter_rules()
                 if r.endpoint != "static"]
        self.assertEqual(len(rules), 36)
        self.assertIn("/api/webhook/outcomes",
                      [str(r) for r in rules])

    def test_default_limit_newest_first(self):
        stamps = [datetime(2026, 12, 12, hour, 0, 0,
                           tzinfo=timezone.utc) for hour in (1, 2, 3)]
        self.write(*[_record(event="setup_admitted", ts=stamps[0]),
                     _record(event="cycle_withheld", ts=stamps[1]),
                     _record(event="cycle_recovered", ts=stamps[2])])
        resp = self.get_outcomes()
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertEqual(payload["scope"], "scanner_and_web")
        self.assertTrue(payload["available"])
        self.assertTrue(payload["exists"])
        self.assertEqual(payload["limit"], 20)
        self.assertEqual(payload["count"], 3)
        self.assertEqual(payload["total"], 3)
        self.assertEqual([r["event"] for r in payload["records"]],
                         ["cycle_recovered", "cycle_withheld",
                          "setup_admitted"])
        self.assertEqual(payload["records"][0]["host"],
                         "hooks.example.com")

    def test_limit_param_validated_and_clamped(self):
        self.write(*[_record() for _ in range(105)])
        resp = self.get_outcomes("?limit=3")
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertEqual(payload["limit"], 3)
        self.assertEqual(payload["count"], 3)
        self.assertEqual(payload["total"], 105)
        resp = self.get_outcomes("?limit=500")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()["limit"], 100)
        self.assertEqual(resp.get_json()["count"], 100)
        for bad in ("?limit=abc", "?limit=0", "?limit=",
                    "?limit=1&limit=2", "?limit=+5", "?limit=5_0",
                    "?limit=%205"):
            resp = self.get_outcomes(bad)
            self.assertEqual(resp.status_code, 400, bad)
            self.assertIn("limit", resp.get_json()["error"])

    def test_missing_and_corrupt_history_never_500(self):
        resp = self.get_outcomes()
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertTrue(payload["available"])
        self.assertFalse(payload["exists"])
        self.assertEqual(payload["records"], [])
        self.write(extra="garbage SECRETTOKEN\nmore garbage\n")
        resp = self.get_outcomes()
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertEqual(payload["total"], 0)
        self.assertEqual(payload["corrupt"], 2)
        self.assertNotIn(b"SECRETTOKEN", resp.data)

    def test_unexpected_failure_is_unavailable_not_500(self):
        self.write(_record())
        with patch.object(webhook_alerts, "recent_outcomes",
                          side_effect=RuntimeError("boom SECRET")):
            resp = self.get_outcomes()
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertFalse(payload["available"])
        self.assertEqual(payload["records"], [])
        self.assertNotIn(b"SECRET", resp.data)

    def test_dashboard_panel_list_and_scope_wording(self):
        html = (ROOT / "dashboard.html").read_text(encoding="utf-8")
        self.assertIn('id="webhook-outcome-list"', html)
        self.assertIn('id="webhook-outcomes-note"', html)
        js = (ROOT / "static" / "webhook_status.js").read_text(
            encoding="utf-8")
        self.assertIn("/api/webhook/outcomes", js)
        self.assertIn("summariseRecentOutcomes", js)
        self.assertIn("formatOutcome", js)
        self.assertIn("scanner_and_web", js)
        self.assertIn("textContent", js)
        self.assertNotIn("innerHTML", js)
        css = (ROOT / "static" / "webhook_status.css").read_text(
            encoding="utf-8")
        self.assertIn("webhook-outcome-list", css)


if __name__ == "__main__":
    unittest.main()
