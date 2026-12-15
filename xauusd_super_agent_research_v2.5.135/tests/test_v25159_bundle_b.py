"""v2.5.159 Bundle B — CSV truncated honesty (audit L2).

Both CSV builders and both CSV routes computed truncated as
``total > len(rows)``, ignoring the offset — so the last page
claimed more exists (``X-*-Truncated: true`` plus "; page with
?offset= for the rest") when the file already held the last
row, and an empty out-of-range page said the same when there
were no rows and no rest. The fix is one condition, in both
builders and both route headers: truncated is
``offset + len(rows) < total``. The marker and its "for the
rest" suffix appear only when a rest exists; an empty
out-of-range page keeps a disclosure line ("# showing no rows
(offset N) of M …") that promises no rest.

The JSON ``truncated`` field on the outcomes payload is
tail-scoped (file-cap disclosure from read_history), not
page-scoped, and is NOT part of this change.
"""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import journal_csv
import outcome_csv
import webhook_alerts
from journal_csv import InvalidJournalExport
from outcome_csv import InvalidOutcomeExport

ROOT = Path(__file__).resolve().parents[1]
TMP = str(Path.home() / "workspace" / ".tmp-v25159" / "b" / "work")


def setUpModule():
    Path(TMP).mkdir(parents=True, exist_ok=True)


def _record(event="cycle_recovered", outcome="delivered",
            host="hooks.example.com", process="web", error=None,
            reason=None, ts=None):
    return {"ts_utc": (ts or datetime.now(timezone.utc)).isoformat(),
            "event": event, "outcome": outcome, "host": host,
            "process": process, "error": error, "reason": reason}


def _row(**overrides):
    row = {"cycle_id": "c1", "state": "committed", "scan_count": 1,
           "started_utc": "2026-12-15T10:00:00+00:00",
           "committed_utc": "2026-12-15T10:00:01+00:00",
           "owner": "test",
           "heartbeat_utc": "2026-12-15T10:00:01+00:00"}
    row.update(overrides)
    return row


class OutcomeCsvTruncatedTests(unittest.TestCase):
    def test_last_page_has_no_marker(self):
        content = outcome_csv.outcome_csv(
            [_record(), _record()], total=5, limit=2, offset=3)
        self.assertNotIn("truncated", content)
        self.assertNotIn("for the rest", content)

    def test_middle_page_still_truncated_with_suffix(self):
        content = outcome_csv.outcome_csv(
            [_record(), _record()], total=5, limit=2, offset=2)
        self.assertIn("# truncated: showing rows 3–4 of 5 "
                      "matching outcomes (limit 2)", content)
        self.assertIn("; page with ?offset= for the rest", content)

    def test_empty_page_discloses_without_promising_a_rest(self):
        content = outcome_csv.outcome_csv(
            [], total=5, limit=2, offset=99)
        self.assertIn("# showing no rows (offset 99) "
                      "of 5 matching outcomes (limit 2)", content)
        self.assertNotIn("truncated", content)
        self.assertNotIn("for the rest", content)

    def test_first_page_behaviour_unchanged(self):
        content = outcome_csv.outcome_csv(
            [_record(), _record()], total=5, limit=2)
        self.assertIn("# truncated: showing 2 of 5 matching "
                      "outcomes (limit 2)", content)
        self.assertIn("; narrow the event filter or raise the "
                      "limit (max 100) for the rest", content)


class JournalCsvTruncatedTests(unittest.TestCase):
    def test_last_page_has_no_marker(self):
        text = journal_csv.journal_csv(
            [_row(), _row(cycle_id="c2")], total=12, limit=2,
            offset=10)
        self.assertNotIn("truncated", text)
        self.assertNotIn("for the rest", text)

    def test_middle_page_still_truncated_with_suffix(self):
        text = journal_csv.journal_csv(
            [_row()], total=9, limit=1, offset=2)
        self.assertIn("# truncated: showing rows 3–3 of 9 matching "
                      "cycles (limit 1)", text)
        self.assertIn("; page with ?offset= for the rest", text)

    def test_empty_page_discloses_without_promising_a_rest(self):
        text = journal_csv.journal_csv(
            [], total=12, limit=2, offset=12)
        self.assertIn("# showing no rows (offset 12) "
                      "of 12 matching cycles (limit 2)", text)
        self.assertNotIn("truncated", text)
        self.assertNotIn("for the rest", text)

    def test_first_page_behaviour_unchanged(self):
        text = journal_csv.journal_csv(
            [_row()], total=9, limit=1)
        self.assertIn("# truncated: showing 1 of 9 matching "
                      "cycles (limit 1)", text)
        self.assertIn("; narrow the state/window filters or raise "
                      "the limit (max 500) for the rest", text)


class _HistoryCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=TMP)
        self.addCleanup(self._tmp.cleanup)
        self.data_dir = Path(self._tmp.name)
        self.history = self.data_dir / webhook_alerts.HISTORY_FILENAME
        webhook_alerts._outcome_cache.clear()
        self.addCleanup(webhook_alerts._outcome_cache.clear)

    def write_numbered(self, count, event="cycle_recovered"):
        now = datetime.now(timezone.utc)
        self.history.write_text(
            "".join(json.dumps(_record(
                event=event,
                ts=now - timedelta(minutes=i)), sort_keys=True) + "\n"
                for i in reversed(range(count))),
            encoding="utf-8")


class OutcomesCsvRouteTruncatedTests(_HistoryCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        cls.client = server.app.test_client()

    def get_outcomes(self, query=""):
        with patch.object(webhook_alerts, "DATA_DIR", self.data_dir):
            return self.client.get(f"/api/webhook/outcomes{query}")

    def test_last_page_header_false_and_no_marker(self):
        self.write_numbered(5)
        resp = self.get_outcomes("?format=csv&limit=2&offset=4")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers["X-Outcomes-Total"], "5")
        self.assertEqual(resp.headers["X-Outcomes-Returned"], "1")
        self.assertEqual(resp.headers["X-Outcomes-Truncated"], "false")
        self.assertNotIn("truncated", resp.get_data(as_text=True))
        self.assertNotIn("for the rest", resp.get_data(as_text=True))

    def test_empty_page_header_false_and_disclosure_only(self):
        self.write_numbered(5)
        resp = self.get_outcomes("?format=csv&limit=2&offset=99")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers["X-Outcomes-Truncated"], "false")
        text = resp.get_data(as_text=True)
        self.assertIn("showing no rows (offset 99) of 5", text)
        self.assertNotIn("truncated", text)
        self.assertNotIn("for the rest", text)

    def test_middle_page_header_true(self):
        self.write_numbered(5)
        resp = self.get_outcomes("?format=csv&limit=2&offset=2")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers["X-Outcomes-Truncated"], "true")
        self.assertIn("# truncated: showing rows 3–4 of 5",
                      resp.get_data(as_text=True))


class JournalCsvRouteTruncatedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        cls.client = server.app.test_client()

    def _get(self, query):
        def fake_page(limit=20, state=None, since_utc=None,
                      offset=0):
            # An honest page: empty past the total, one row else.
            return ([_row()] if offset < 9 else [], 9)

        def fake_recent(limit=20, state=None, since_utc=None,
                        offset=0):
            return ([_row()], 9, {
                "committed": 9, "committed_after_recovery": 0,
                "recovered_incomplete": 0, "staged": 0, "other": 0})

        with patch.object(self.server, "DB_AVAILABLE", True), \
                patch.object(self.server, "recent_cycles_with_total",
                             fake_page), \
                patch.object(self.server, "recent_cycles_with_summary",
                             fake_recent):
            return self.client.get(f"/api/system/cycles{query}")

    def test_last_page_header_false_and_no_marker(self):
        resp = self._get("?format=csv&limit=1&offset=8")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers["X-Journal-Total"], "9")
        self.assertEqual(resp.headers["X-Journal-Returned"], "1")
        self.assertEqual(resp.headers["X-Journal-Truncated"], "false")
        self.assertNotIn("truncated", resp.get_data(as_text=True))
        self.assertNotIn("for the rest", resp.get_data(as_text=True))

    def test_empty_page_header_false_and_disclosure_only(self):
        resp = self._get("?format=csv&limit=1&offset=99")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers["X-Journal-Truncated"], "false")
        text = resp.get_data(as_text=True)
        self.assertIn("showing no rows (offset 99) of 9", text)
        self.assertNotIn("truncated", text)
        self.assertNotIn("for the rest", text)

    def test_middle_page_header_true(self):
        resp = self._get("?format=csv&limit=1&offset=2")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers["X-Journal-Truncated"], "true")
        self.assertIn("# truncated: showing rows 3–3 of 9",
                      resp.get_data(as_text=True))
