"""v2.5.158 Bundle B — journal list paging past 500 (audit L2).

The journal has the same wall as outcomes, one cap higher:
recent_cycles_with_summary() read "... ORDER BY rowid DESC
LIMIT ?", so the JSON list and the CSV both stopped at 500 and
a journal with more than 500 matching cycles in a window could
not be browsed past it. The fix is equally small — OFFSET ? is
a one-line parameterised change on the same query (a slice of
the Python-filtered list on the windowed path) — but it is a
separate surface (SQL read path, journal panel, journal CSV
marker), so it is its own bundle, not folded into Bundle A.

- GET /api/system/cycles takes ?offset= (JSON + CSV) with the
  same strict-ASCII-digits, at-most-once discipline as ?limit=
  (empty, repeated or non-integer is a 400; 0 is a valid
  offset, the first page); the JSON filter block echoes it as
  "offset", "total" stays the matching count and "count" the
  page size, and "by_state" stays unpaged (it describes the
  whole matching set).
- An out-of-range offset returns an empty page with the honest
  total, never a 400. Newest-first order is preserved across
  pages: no row repeated or skipped.
- The CSV form takes the same offset (X-Journal-Offset header)
  and its truncation marker names the slice when offset is set
  ("showing rows 501–1000 of 1500…"), never a bare "showing 500
  of 1500" on page 2; an empty out-of-range page says so.
- The panel "Load older cycles" pager (Node harness in
  journal_panel.test.cjs) offers the next page while
  offset + shown < total, at any page size.
"""
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import database as db
import journal_csv
from journal_csv import InvalidJournalExport

ROOT = Path(__file__).resolve().parents[1]
TMP = str(Path.home() / "workspace" / ".tmp-v25158" / "b" / "work")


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


class _DbCase(unittest.TestCase):
    def _db(self, folder):
        patchers = [patch.object(db, "DB_PATH", Path(folder) / "scanner.db"),
                    patch.object(db, "DATA_DIR", Path(folder))]
        for p in patchers:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in patchers])
        db.init_db()

    def _seed(self, count, state="committed"):
        for i in range(count):
            db.begin_cycle(f"c{i}", 1)
            if state == "committed":
                db.commit_cycle(f"c{i}")


class SqlOffsetTests(_DbCase):
    def test_pages_partition_newest_first_no_repeat_no_skip(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed(7)
            pages = [db.recent_cycles_with_summary(3, offset=n)
                     for n in (0, 3, 6)]
            self.assertEqual([p[1] for p in pages], [7, 7, 7])
            self.assertEqual([len(p[0]) for p in pages], [3, 3, 1])
            seen = [r["cycle_id"] for p in pages for r in p[0]]
            self.assertEqual(seen, ["c6", "c5", "c4", "c3", "c2",
                                    "c1", "c0"])
            # by_state is unpaged: the whole matching set.
            self.assertEqual(pages[1][2]["committed"], 7)

    def test_out_of_range_offset_is_an_empty_page(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed(7)
            rows, total, by_state = db.recent_cycles_with_summary(
                3, offset=99)
            self.assertEqual(rows, [])
            self.assertEqual(total, 7)
            self.assertEqual(by_state["committed"], 7)

    def test_offset_combines_with_state_filter(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed(4)
            db.begin_cycle("s0", 1)
            db.begin_cycle("s1", 1)
            rows, total, _ = db.recent_cycles_with_summary(
                2, state="staged", offset=1)
            self.assertEqual(total, 2)
            self.assertEqual([r["cycle_id"] for r in rows], ["s0"])
            rows, total, _ = db.recent_cycles_with_summary(
                2, state="committed", offset=2)
            self.assertEqual(total, 4)
            self.assertEqual([r["cycle_id"] for r in rows],
                             ["c1", "c0"])

    def test_windowed_offset_slices_after_python_filter(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed(5)
            since = (datetime.now(timezone.utc)
                     - timedelta(days=1)).isoformat()
            rows, total, _ = db.recent_cycles_with_summary(
                2, since_utc=since, offset=2)
            self.assertEqual(total, 5)
            self.assertEqual([r["cycle_id"] for r in rows],
                             ["c2", "c1"])
            rows, total, _ = db.recent_cycles_with_summary(
                2, since_utc=since, offset=99)
            self.assertEqual(rows, [])
            self.assertEqual(total, 5)

    def test_recent_cycles_and_with_total_thread_offset(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed(5)
            rows = db.recent_cycles(2, offset=3)
            self.assertEqual([r["cycle_id"] for r in rows],
                             ["c1", "c0"])
            rows, total = db.recent_cycles_with_total(2, offset=3)
            self.assertEqual([r["cycle_id"] for r in rows],
                             ["c1", "c0"])
            self.assertEqual(total, 5)

    def test_bad_offset_falls_back_to_zero(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed(3)
            for bad in (-2, "two", None):
                rows, total, _ = db.recent_cycles_with_summary(
                    2, offset=bad)
                self.assertEqual(len(rows), 2, bad)
                self.assertEqual(rows[0]["cycle_id"], "c2", bad)


class JournalCsvOffsetMarkerTests(unittest.TestCase):
    def test_marker_names_the_slice_on_page_two(self):
        text = journal_csv.journal_csv(
            [_row(), _row(cycle_id="c2")], total=1500, limit=500,
            offset=500)
        self.assertIn("# truncated: showing rows 501–502 of 1500 "
                      "matching cycles (limit 500)", text)
        self.assertNotIn("showing 2 of 1500", text)

    def test_marker_names_slice_with_filters(self):
        text = journal_csv.journal_csv(
            [_row()], total=9, limit=1, offset=2,
            state="committed", window="7d")
        self.assertIn("# truncated: showing rows 3–3 of 9 matching "
                      "cycles for state committed in the last 7 days "
                      "(limit 1)", text)

    def test_empty_out_of_range_page_marker_says_so(self):
        # v2.5.159 Bundle B (audit L2): an empty out-of-range
        # page keeps its disclosure line but no longer claims
        # a truncation or a rest that does not exist.
        text = journal_csv.journal_csv(
            [], total=1500, limit=500, offset=9999)
        self.assertIn("# showing no rows (offset 9999) "
                      "of 1500 matching cycles (limit 500)", text)
        self.assertNotIn("truncated", text)
        self.assertNotIn("for the rest", text)

    def test_first_page_marker_unchanged(self):
        text = journal_csv.journal_csv([_row()], total=9, limit=1)
        self.assertIn("# truncated: showing 1 of 9 matching "
                      "cycles (limit 1)", text)
        self.assertNotIn("rows 1", text)

    def test_slice_past_total_or_negative_offset_rejects(self):
        with self.assertRaises(InvalidJournalExport):
            journal_csv.journal_csv([_row(), _row()], total=3,
                                    limit=2, offset=2)
        with self.assertRaises(InvalidJournalExport):
            journal_csv.journal_csv([_row()], total=9, limit=1,
                                    offset=-1)
        with self.assertRaises(InvalidJournalExport):
            journal_csv.journal_csv([_row()], total=9, limit=1,
                                    offset=True)


class CyclesOffsetRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        cls.client = server.app.test_client()

    def _get(self, query):
        calls = []

        def fake_page(limit=20, state=None, since_utc=None,
                      offset=0):
            calls.append(("total", limit, state, since_utc, offset))
            # An honest page: empty past the total, one row else.
            return ([_row()] if offset < 9 else [], 9)

        def fake_recent(limit=20, state=None, since_utc=None,
                        offset=0):
            calls.append(("summary", limit, state, since_utc,
                          offset))
            return ([_row()], 9, {
                "committed": 9, "committed_after_recovery": 0,
                "recovered_incomplete": 0, "staged": 0, "other": 0})

        with patch.object(self.server, "DB_AVAILABLE", True), \
                patch.object(self.server, "recent_cycles_with_total",
                             fake_page), \
                patch.object(self.server, "recent_cycles_with_summary",
                             fake_recent):
            return self.client.get(f"/api/system/cycles{query}"), calls

    def test_offset_pages_and_echoes_in_filter(self):
        resp, calls = self._get("?limit=1&offset=2")
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertEqual(payload["filter"]["offset"], 2)
        self.assertEqual(payload["filter"]["limit"], 1)
        self.assertEqual(payload["total"], 9)
        self.assertEqual(payload["count"], 1)
        self.assertEqual(calls, [("summary", 1, None, None, 2)])

    def test_default_offset_is_zero(self):
        resp, calls = self._get("?limit=1")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()["filter"]["offset"], 0)
        self.assertEqual(calls, [("summary", 1, None, None, 0)])

    def test_bad_offset_is_400_never_first_page(self):
        for query in ("?offset=", "?offset=abc", "?offset=1.5",
                      "?offset=-1", "?offset=1_0", "?offset=+1",
                      "?offset=%201%20", "?offset=%D9%A5",
                      "?offset=2&offset=3", "?offset=2&offset=2"):
            resp, calls = self._get(query)
            self.assertEqual(resp.status_code, 400, query)
            self.assertEqual(calls, [], query)
            self.assertIn("offset", resp.get_json()["error"], query)

    def test_offset_leading_zeros_and_huge_still_work(self):
        resp, calls = self._get("?offset=002")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()["filter"]["offset"], 2)
        self.assertEqual(calls, [("summary", 20, None, None, 2)])
        resp, calls = self._get("?offset=" + "9" * 5000)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()["filter"]["offset"],
                         1000000000)
        self.assertEqual(calls, [("summary", 20, None, None,
                                  1000000000)])

    def test_csv_page_two_marker_and_offset_header(self):
        resp, calls = self._get("?format=csv&limit=1&offset=2")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers["X-Journal-Offset"], "2")
        self.assertEqual(resp.headers["X-Journal-Total"], "9")
        self.assertEqual(resp.headers["X-Journal-Returned"], "1")
        self.assertEqual(calls, [("total", 1, None, None, 2)])
        self.assertIn("showing rows 3–3 of 9 matching cycles",
                      resp.get_data(as_text=True))
        self.assertNotIn("showing 1 of 9",
                         resp.get_data(as_text=True))

    def test_csv_out_of_range_page_marker(self):
        resp, calls = self._get("?format=csv&limit=1&offset=99")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers["X-Journal-Offset"], "99")
        self.assertIn("showing no rows (offset 99) of 9",
                      resp.get_data(as_text=True))

    def test_panel_pager_wiring(self):
        html = (ROOT / "dashboard.html").read_text(encoding="utf-8")
        self.assertIn('id="journal-load-older"', html)
        self.assertIn("Load older cycles", html)
        js = (ROOT / "static" / "journal_panel.js").read_text(
            encoding="utf-8")
        # v2.5.160 Bundle A: the refresh now also passes the
        # pinned window bound on later pages.
        self.assertIn("buildCyclesUrl(requestedFilter,"
                      "journalExpanded?500:20,requestedWindow,"
                      "wantTrends,journalExpanded?journalOffset:0,"
                      "journalExpanded&&journalOffset>0?"
                      "pinnedSinceUtc:null)",
                      js)
        self.assertIn("journalOffset+=lastCyclesCount", js)
        self.assertIn("moreCyclesAvailable", js)
        self.assertIn("offset+data.cycles.length<data.total", js)
