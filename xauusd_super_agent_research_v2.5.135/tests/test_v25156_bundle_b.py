"""v2.5.156 Bundle B — outcomes CSV filter attribution (audit §4 L2).

A downloaded outcomes CSV carried no record of the filters that
produced it: the route set X-Outcomes-Total/Returned/Truncated
but no X-Outcomes-Event, X-Outcomes-Window or X-Outcomes-Since,
and the file itself said only "matching outcomes" in its
truncation marker. A saved file was unattributable to its filter
selection.

- GET /api/webhook/outcomes?format=csv now sets the three
  headers (null event/window echoed as absent headers, never
  invented; Since follows Window, since since_utc is only set
  when a window was asked for) and the truncation marker names
  the active filters ("... matching outcomes for event X in the
  last 24 hours ...", omitting absent filters).
- The journal CSV is untouched (audit Info I5, not rescoped).
"""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import outcome_csv
import webhook_alerts
from outcome_csv import InvalidOutcomeExport

ROOT = Path(__file__).resolve().parents[1]
TMP = str(Path.home() / "workspace" / ".tmp-v25156" / "b" / "work")


def setUpModule():
    Path(TMP).mkdir(parents=True, exist_ok=True)


def _record(event="cycle_recovered", outcome="delivered",
            host="hooks.example.com", process="web", error=None,
            reason=None, ts=None):
    return {"ts_utc": (ts or datetime.now(timezone.utc)).isoformat(),
            "event": event, "outcome": outcome, "host": host,
            "process": process, "error": error, "reason": reason}


class OutcomeCsvMarkerTests(unittest.TestCase):
    def test_marker_names_event_and_window(self):
        rows = [_record() for _ in range(2)]
        content = outcome_csv.outcome_csv(
            rows, total=9, limit=2, event="cycle_recovered",
            window="24h")
        self.assertIn("# truncated: showing 2 of 9 matching outcomes "
                      "for event cycle_recovered in the last 24 hours "
                      "(limit 2)", content)

    def test_marker_names_each_filter_alone(self):
        rows = [_record() for _ in range(2)]
        content = outcome_csv.outcome_csv(rows, total=9, limit=2,
                                          window="7d")
        self.assertIn("matching outcomes in the last 7 days "
                      "(limit 2)", content)
        self.assertNotIn("for event", content)
        content = outcome_csv.outcome_csv(
            rows, total=9, limit=2, event="setup_admitted")
        self.assertIn("matching outcomes for event setup_admitted "
                      "(limit 2)", content)
        self.assertNotIn("in the last", content)
        content = outcome_csv.outcome_csv(rows, total=9, limit=2,
                                          window="30d")
        self.assertIn("in the last 30 days", content)

    def test_unfiltered_marker_names_no_filter(self):
        rows = [_record() for _ in range(2)]
        content = outcome_csv.outcome_csv(rows, total=9, limit=2)
        self.assertIn("# truncated: showing 2 of 9 matching "
                      "outcomes (limit 2)", content)
        self.assertNotIn("for event", content)
        self.assertNotIn("in the last", content)

    def test_unknown_window_or_bad_event_rejects_export(self):
        rows = [_record() for _ in range(2)]
        with self.assertRaises(InvalidOutcomeExport):
            outcome_csv.outcome_csv(rows, total=9, limit=2,
                                    window="1d")
        with self.assertRaises(InvalidOutcomeExport):
            outcome_csv.outcome_csv(rows, total=9, limit=2, event=7)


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


class OutcomesCsvAttributionRouteTests(HistoryCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        cls.client = server.app.test_client()

    def get_outcomes(self, query=""):
        with patch.object(webhook_alerts, "DATA_DIR", self.data_dir):
            return self.client.get(f"/api/webhook/outcomes{query}")

    def test_filtered_csv_carries_event_window_since_headers(self):
        now = datetime.now(timezone.utc)
        self.write(*[_record(event="cycle_recovered",
                             ts=now - timedelta(hours=i))
                     for i in range(3)],
                   _record(event="setup_admitted",
                           ts=now - timedelta(hours=4)))
        resp = self.get_outcomes(
            "?format=csv&event=cycle_recovered&window=24h&limit=2")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers["X-Outcomes-Total"], "3")
        self.assertEqual(resp.headers["X-Outcomes-Event"],
                         "cycle_recovered")
        self.assertEqual(resp.headers["X-Outcomes-Window"], "24h")
        since = datetime.fromisoformat(
            resp.headers["X-Outcomes-Since"])
        # The bound is the server clock minus 24h, to the second.
        self.assertLess(abs((since - (now - timedelta(hours=24)))
                            .total_seconds()), 5)
        text = resp.data.decode("utf-8")
        self.assertIn("# truncated: showing 2 of 3 matching outcomes "
                      "for event cycle_recovered in the last 24 hours "
                      "(limit 2)", text)

    def test_unfiltered_csv_has_no_filter_headers(self):
        self.write(*[_record() for _ in range(3)])
        resp = self.get_outcomes("?format=csv&limit=2")
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("X-Outcomes-Event", resp.headers)
        self.assertNotIn("X-Outcomes-Window", resp.headers)
        self.assertNotIn("X-Outcomes-Since", resp.headers)
        text = resp.data.decode("utf-8")
        self.assertIn("# truncated: showing 2 of 3 matching "
                      "outcomes (limit 2)", text)
        self.assertNotIn("for event", text)
        self.assertNotIn("in the last", text)

    def test_window_only_csv_names_window_not_event(self):
        now = datetime.now(timezone.utc)
        self.write(*[_record(ts=now - timedelta(hours=i))
                     for i in range(3)],
                   *[_record(ts=now - timedelta(days=10 + i))
                     for i in range(3)])
        resp = self.get_outcomes("?format=csv&window=7d&limit=2")
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("X-Outcomes-Event", resp.headers)
        self.assertEqual(resp.headers["X-Outcomes-Window"], "7d")
        self.assertIn("X-Outcomes-Since", resp.headers)
        text = resp.data.decode("utf-8")
        self.assertIn("matching outcomes in the last 7 days "
                      "(limit 2)", text)
        self.assertNotIn("for event", text)


if __name__ == "__main__":
    unittest.main()
