"""v2.5.158 Bundle A — outcomes pagination past 100 (audit L1).

The v2.5.157 audit priced this M ("needs offset/cursor + tail-read
redesign"); the premise was wrong. read_history() already
materialises the whole bounded tail (history pruned to ≤1,000
records / 90 days / 512 KiB; the reader tail-reads up to 4 MiB),
so ?offset= is a slice of a list already held, not a redesign.

- GET /api/webhook/outcomes takes ?offset= with the same
  strict-ASCII-digits, at-most-once discipline as ?limit= (empty,
  repeated or non-integer is a 400; 0 is a valid offset, the
  first page); recent_outcomes(offset=...) threads it through;
  the payload echoes "offset", "total" stays the
  matching-in-tail count and "count" the page size.
- An out-of-range offset returns an empty page with the honest
  total, never a 400. Pages beyond the bounded tail are
  genuinely unavailable — total is tail-scoped and truncated
  already discloses it.
- The CSV form takes the same offset (X-Outcomes-Offset header)
  and its truncation marker names the slice when offset is set
  ("showing rows 101–200 of 950…"), never a bare "showing 100
  of 950" on page 2; an empty out-of-range page says so.
- The panel "Load older outcomes" pager (Node harness in
  webhook_status.test.cjs) offers the next page while
  offset + count < total, at any page size.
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
TMP = str(Path.home() / "workspace" / ".tmp-v25158" / "a" / "work")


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

    def write_numbered(self, count, event="cycle_recovered"):
        now = datetime.now(timezone.utc)
        # Append oldest first, as the production writers do, so
        # the newest record is last in the file and first out
        # of recent_outcomes().
        self.write(*[_record(event=event,
                             ts=now - timedelta(minutes=i))
                     for i in reversed(range(count))])
        return now


class RecentOutcomesOffsetTests(HistoryCase):
    def test_offset_slices_newest_first_without_repeating(self):
        self.write_numbered(5)
        first = webhook_alerts.recent_outcomes(
            path=self.history, limit=2, offset=0)
        second = webhook_alerts.recent_outcomes(
            path=self.history, limit=2, offset=2)
        third = webhook_alerts.recent_outcomes(
            path=self.history, limit=2, offset=4)
        self.assertEqual(first["total"], 5)
        self.assertEqual([p["count"] for p in (first, second, third)],
                         [2, 2, 1])
        self.assertEqual([p["offset"] for p in (first, second, third)],
                         [0, 2, 4])
        seen = [r["ts_utc"] for p in (first, second, third)
                for r in p["records"]]
        self.assertEqual(len(seen), 5)
        self.assertEqual(len(set(seen)), 5)
        self.assertEqual(seen, sorted(seen, reverse=True))

    def test_out_of_range_offset_is_an_empty_page_not_an_error(self):
        self.write_numbered(5)
        page = webhook_alerts.recent_outcomes(
            path=self.history, limit=2, offset=99)
        self.assertEqual(page["records"], [])
        self.assertEqual(page["count"], 0)
        self.assertEqual(page["total"], 5)
        self.assertEqual(page["offset"], 99)
        self.assertTrue(page["available"])

    def test_offset_applies_after_event_and_window_filters(self):
        now = datetime.now(timezone.utc)
        self.write(*[_record(event="cycle_recovered",
                             ts=now - timedelta(minutes=i))
                     for i in range(3)],
                   *[_record(event="webhook",
                             ts=now - timedelta(minutes=10 + i))
                     for i in range(2)])
        page = webhook_alerts.recent_outcomes(
            path=self.history, limit=1, offset=1,
            event="cycle_recovered")
        self.assertEqual(page["total"], 3)
        self.assertEqual(page["count"], 1)
        self.assertEqual(page["records"][0]["event"],
                         "cycle_recovered")
        windowed = webhook_alerts.recent_outcomes(
            path=self.history, limit=1, offset=1, window="24h",
            now=now)
        self.assertEqual(windowed["total"], 5)
        self.assertEqual(windowed["count"], 1)

    def test_bad_offset_falls_back_to_zero_never_raises(self):
        self.write_numbered(3)
        for bad in (-3, "two", None, 1.5):
            page = webhook_alerts.recent_outcomes(
                path=self.history, limit=2, offset=bad)
            self.assertEqual(page["offset"], 0, bad)
            self.assertEqual(page["count"], 2, bad)


class OutcomeCsvOffsetMarkerTests(unittest.TestCase):
    def test_marker_names_the_slice_on_page_two(self):
        rows = [_record() for _ in range(2)]
        content = outcome_csv.outcome_csv(
            rows, total=5, limit=2, offset=2)
        self.assertIn("# truncated: showing rows 3–4 of 5 "
                      "matching outcomes (limit 2)", content)
        self.assertNotIn("showing 2 of 5", content)

    def test_marker_names_slice_with_filters(self):
        rows = [_record() for _ in range(2)]
        content = outcome_csv.outcome_csv(
            rows, total=150, limit=2, offset=100,
            event="cycle_recovered", window="24h")
        self.assertIn("# truncated: showing rows 101–102 of 150 "
                      "matching outcomes for event cycle_recovered "
                      "in the last 24 hours (limit 2)", content)

    def test_empty_out_of_range_page_marker_says_so(self):
        # v2.5.159 Bundle B (audit L2): an empty out-of-range
        # page keeps its disclosure line but no longer claims
        # a truncation or a rest that does not exist.
        content = outcome_csv.outcome_csv(
            [], total=5, limit=2, offset=99)
        self.assertIn("# showing no rows (offset 99) "
                      "of 5 matching outcomes (limit 2)", content)
        self.assertNotIn("truncated", content)
        self.assertNotIn("for the rest", content)

    def test_first_page_marker_unchanged(self):
        rows = [_record() for _ in range(2)]
        content = outcome_csv.outcome_csv(rows, total=5, limit=2)
        self.assertIn("# truncated: showing 2 of 5 matching "
                      "outcomes (limit 2)", content)
        self.assertNotIn("rows 1", content)

    def test_slice_past_total_or_negative_offset_rejects(self):
        rows = [_record() for _ in range(2)]
        with self.assertRaises(InvalidOutcomeExport):
            outcome_csv.outcome_csv(rows, total=3, limit=2, offset=2)
        with self.assertRaises(InvalidOutcomeExport):
            outcome_csv.outcome_csv(rows, total=5, limit=2, offset=-1)
        with self.assertRaises(InvalidOutcomeExport):
            outcome_csv.outcome_csv(rows, total=5, limit=2, offset=True)


class OutcomesOffsetRouteTests(HistoryCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        cls.client = server.app.test_client()

    def get_outcomes(self, query=""):
        with patch.object(webhook_alerts, "DATA_DIR", self.data_dir):
            return self.client.get(f"/api/webhook/outcomes{query}")

    def test_offset_pages_and_echoes(self):
        self.write_numbered(5)
        first = self.get_outcomes("?limit=2")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.get_json()["offset"], 0)
        second = self.get_outcomes("?limit=2&offset=2")
        self.assertEqual(second.status_code, 200)
        payload = second.get_json()
        self.assertEqual(payload["offset"], 2)
        self.assertEqual(payload["total"], 5)
        self.assertEqual(payload["count"], 2)
        self.assertEqual(
            [r["ts_utc"] for r in payload["records"]],
            [r["ts_utc"] for r in webhook_alerts.recent_outcomes(
                path=self.history, limit=2,
                offset=2)["records"]])
        third = self.get_outcomes("?limit=2&offset=4")
        self.assertEqual(third.get_json()["count"], 1)

    def test_out_of_range_offset_is_200_with_honest_total(self):
        self.write_numbered(5)
        resp = self.get_outcomes("?limit=2&offset=99")
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertEqual(payload["records"], [])
        self.assertEqual(payload["count"], 0)
        self.assertEqual(payload["total"], 5)
        self.assertEqual(payload["offset"], 99)

    def test_bad_offset_is_400_never_first_page(self):
        self.write_numbered(3)
        for query in ("?offset=", "?offset=abc", "?offset=1.5",
                      "?offset=-1", "?offset=1_0", "?offset=+1",
                      "?offset=%201%20", "?offset=%D9%A5",
                      "?offset=2&offset=3", "?offset=2&offset=2"):
            resp = self.get_outcomes(query)
            self.assertEqual(resp.status_code, 400, query)
            self.assertIn("offset", resp.get_json()["error"], query)

    def test_offset_leading_zeros_and_huge_still_work(self):
        self.write_numbered(3)
        resp = self.get_outcomes("?offset=002")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()["offset"], 2)
        self.assertEqual(resp.get_json()["count"], 1)
        resp = self.get_outcomes("?offset=" + "9" * 5000)
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertEqual(payload["records"], [])
        self.assertEqual(payload["total"], 3)

    def test_csv_page_two_marker_and_offset_header(self):
        self.write_numbered(5)
        resp = self.get_outcomes("?format=csv&limit=2&offset=2")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers["X-Outcomes-Offset"], "2")
        self.assertEqual(resp.headers["X-Outcomes-Total"], "5")
        self.assertEqual(resp.headers["X-Outcomes-Returned"], "2")
        self.assertIn("showing rows 3–4 of 5 matching outcomes",
                      resp.get_data(as_text=True))
        self.assertNotIn("showing 2 of 5", resp.get_data(as_text=True))

    def test_csv_out_of_range_page_marker(self):
        self.write_numbered(5)
        resp = self.get_outcomes("?format=csv&limit=2&offset=99")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers["X-Outcomes-Offset"], "99")
        self.assertIn("showing no rows (offset 99) of 5",
                      resp.get_data(as_text=True))

    def test_panel_pager_wiring(self):
        js = (ROOT / "static" / "webhook_status.js").read_text(
            encoding="utf-8")
        # v2.5.160 Bundle A: the refresh now also passes the
        # pinned window bound on later pages.
        self.assertIn("buildOutcomesUrl(requestedEvent,expanded?100:20,"
                      "requestedWindow,expanded?outcomesOffset:0,"
                      "expanded&&outcomesOffset>0?pinnedSinceUtc:null)",
                      js)
        self.assertIn("outcomesOffset+=lastOutcomesCount", js)
        self.assertIn("offset+payload.count<payload.total", js)
        self.assertIn("'Load older outcomes'", js)
