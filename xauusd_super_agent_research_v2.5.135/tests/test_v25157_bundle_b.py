"""v2.5.157 Bundle B — journal CSV attribution (audit §3 L2).

A downloaded journal CSV carried no record of the filters that
produced it: the route set X-Journal-Total/Returned/Truncated
but no X-Journal-State, X-Journal-Window or X-Journal-Since,
and the file itself said only "matching cycles" in its
truncation marker. A saved file was unattributable to its state
and window selection. This is the mirror of v2.5.156 Bundle B,
which fixed the same gap for the outcomes CSV; the outcomes CSV
is untouched here.

- GET /api/system/cycles?format=csv now sets the three headers
  (null state/window echoed as absent headers, never invented;
  Since follows Window, since since_utc is only set when a
  window was asked for) and the truncation marker names the
  active filters ("... matching cycles for state committed in
  the last 7 days ...", omitting absent filters).
- The journal JSON form is untouched.
"""
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import journal_csv
from journal_csv import InvalidJournalExport

ROOT = Path(__file__).resolve().parents[1]
TMP = str(Path.home() / "workspace" / ".tmp-v25157" / "b" / "work")


def setUpModule():
    Path(TMP).mkdir(parents=True, exist_ok=True)


def _row(**overrides):
    row = {"cycle_id": "c1", "state": "committed", "scan_count": 1,
           "started_utc": "2026-12-15T10:00:00+00:00",
           "committed_utc": "2026-12-15T10:00:01+00:00",
           "owner": "test",
           "heartbeat_utc": "2026-12-15T10:00:01+00:00"}
    row.update(overrides)
    return row


class JournalCsvMarkerTests(unittest.TestCase):
    def test_marker_names_state_and_window(self):
        text = journal_csv.journal_csv(
            [_row()], total=9, limit=1, state="committed",
            window="7d")
        self.assertIn("# truncated: showing 1 of 9 matching cycles "
                      "for state committed in the last 7 days "
                      "(limit 1)", text)

    def test_marker_names_each_filter_alone(self):
        text = journal_csv.journal_csv(
            [_row()], total=9, limit=1, window="24h")
        self.assertIn("matching cycles in the last 24 hours "
                      "(limit 1)", text)
        self.assertNotIn("for state", text)
        text = journal_csv.journal_csv(
            [_row()], total=9, limit=1, state="staged")
        self.assertIn("matching cycles for state staged "
                      "(limit 1)", text)
        self.assertNotIn("in the last", text)
        text = journal_csv.journal_csv(
            [_row()], total=9, limit=1, window="30d")
        self.assertIn("in the last 30 days", text)

    def test_unfiltered_marker_names_no_filter(self):
        text = journal_csv.journal_csv([_row()], total=9, limit=1)
        self.assertIn("# truncated: showing 1 of 9 matching "
                      "cycles (limit 1)", text)
        self.assertNotIn("for state", text)
        self.assertNotIn("in the last", text)

    def test_unknown_window_or_bad_state_rejects_export(self):
        with self.assertRaises(InvalidJournalExport):
            journal_csv.journal_csv([_row()], total=9, limit=1,
                                    window="1d")
        with self.assertRaises(InvalidJournalExport):
            journal_csv.journal_csv([_row()], total=9, limit=1,
                                    state=7)


class JournalCsvAttributionRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        cls.client = server.app.test_client()

    def _get(self, query, rows=None, total=None):
        page_rows = [_row()] if rows is None else rows
        page_total = len(page_rows) if total is None else total

        def fake_page(limit=20, state=None, since_utc=None, offset=0):
            return page_rows, page_total

        def fake_recent(limit=20, state=None, since_utc=None, offset=0):
            return page_rows, page_total, {
                "committed": 1, "committed_after_recovery": 0,
                "recovered_incomplete": 0, "staged": 0,
                "other": 0}

        with patch.object(self.server, "DB_AVAILABLE", True), \
                patch.object(self.server, "recent_cycles_with_total",
                             fake_page), \
                patch.object(self.server, "recent_cycles_with_summary",
                             fake_recent):
            return self.client.get(f"/api/system/cycles{query}")

    def test_filtered_csv_carries_state_window_since_headers(self):
        now = datetime.now(timezone.utc)
        resp = self._get("?format=csv&state=committed"
                         "&window=24h&limit=1", total=9)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers["X-Journal-Total"], "9")
        self.assertEqual(resp.headers["X-Journal-State"],
                         "committed")
        self.assertEqual(resp.headers["X-Journal-Window"], "24h")
        since = datetime.fromisoformat(
            resp.headers["X-Journal-Since"])
        # The bound is the server clock minus 24h, to the second.
        self.assertLess(abs((since - (now - timedelta(hours=24)))
                            .total_seconds()), 5)
        text = resp.get_data(as_text=True)
        self.assertIn("# truncated: showing 1 of 9 matching cycles "
                      "for state committed in the last 24 hours "
                      "(limit 1)", text)

    def test_unfiltered_csv_has_no_filter_headers(self):
        resp = self._get("?format=csv&limit=1", total=9)
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("X-Journal-State", resp.headers)
        self.assertNotIn("X-Journal-Window", resp.headers)
        self.assertNotIn("X-Journal-Since", resp.headers)
        text = resp.get_data(as_text=True)
        self.assertIn("# truncated: showing 1 of 9 matching "
                      "cycles (limit 1)", text)
        self.assertNotIn("for state", text)
        self.assertNotIn("in the last", text)

    def test_window_only_csv_names_window_not_state(self):
        resp = self._get("?format=csv&window=7d&limit=1", total=9)
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("X-Journal-State", resp.headers)
        self.assertEqual(resp.headers["X-Journal-Window"], "7d")
        self.assertIn("X-Journal-Since", resp.headers)
        text = resp.get_data(as_text=True)
        self.assertIn("matching cycles in the last 7 days "
                      "(limit 1)", text)
        self.assertNotIn("for state", text)

    def test_outcomes_csv_untouched(self):
        # The mirror must not leak journal filters into the
        # outcomes export: its headers stay X-Outcomes-*.
        import outcome_csv
        text = outcome_csv.outcome_csv(
            [{"ts_utc": "2026-12-15T10:00:00+00:00",
              "event": "cycle_recovered", "outcome": "delivered",
              "host": "hooks.example.com", "process": "web",
              "error": None, "reason": None}],
            total=3, limit=1, event="cycle_recovered",
            window="24h")
        self.assertIn("matching outcomes for event "
                      "cycle_recovered in the last 24 hours", text)
        self.assertNotIn("X-Journal", text)
        self.assertNotIn("matching cycles", text)


if __name__ == "__main__":
    unittest.main()
