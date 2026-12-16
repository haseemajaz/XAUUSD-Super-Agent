"""v2.5.151 Bundle C — journal CSV export + docs parity.

- ?format=csv on the existing GET /api/system/cycles (routes stay
  35): same state/window/limit filters and the same 400 discipline
  (empty/repeated/unknown format/state/window/limit, never a silent
  fallback). No format and ?format=json are the unchanged JSON.
- CSV states verbatim (never upgraded), RFC-style escaping for
  quotes/commas/newlines/unicode, spreadsheet formula-injection
  escaping, header row, text/csv + dated attachment filename, and
  truncation stated in X-Journal-* headers plus a trailing marker
  row — never silent.
- Panel download link carrying the current filter selection.
- Digest/journal window vocabulary parity sentence in DOCS.
"""
import csv
import io
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import database as db
import journal_csv

ROOT = Path(__file__).resolve().parents[1]
TMP = str(Path.home() / "workspace" / ".tmp-v25151" / "work")
NOW = datetime(2026, 12, 11, 12, 0, 0, tzinfo=timezone.utc)


def setUpModule():
    Path(TMP).mkdir(parents=True, exist_ok=True)


def _row(**overrides):
    row = {
        "cycle_id": "cycle-1",
        "state": "recovered_incomplete",
        "scan_count": 3,
        "started_utc": "2026-12-11T11:00:00+00:00",
        "committed_utc": None,
        "owner": "web",
        "heartbeat_utc": "2026-12-11T11:00:30+00:00",
    }
    row.update(overrides)
    return row


def _parse(text):
    return list(csv.reader(io.StringIO(text, newline="")))


class TestJournalCsvUnit(unittest.TestCase):
    def test_header_and_states_verbatim(self):
        text = journal_csv.journal_csv([
            _row(),
            _row(cycle_id="cycle-2", state="committed_after_recovery",
                 committed_utc="2026-12-11T11:05:00+00:00"),
            _row(cycle_id="cycle-3", state="legacy_mystery"),
        ], total=3, limit=500)
        rows = _parse(text)
        self.assertEqual(rows[0], list(journal_csv.FIELDS))
        self.assertEqual([r[1] for r in rows[1:]],
                         ["recovered_incomplete",
                          "committed_after_recovery", "legacy_mystery"])
        # None renders empty; no truncation marker when complete.
        self.assertEqual(rows[1][4], "")
        self.assertEqual(len(rows), 4)
        self.assertTrue(text.endswith("\r\n"))

    def test_escaping_quotes_commas_newlines_unicode(self):
        tricky = 'own"er, with\nnewline\r\nand ünïcödé ✓'
        text = journal_csv.journal_csv(
            [_row(cycle_id='a,"b"', owner=tricky)], total=1)
        rows = _parse(text)
        self.assertEqual(rows[1][0], 'a,"b"')
        self.assertEqual(rows[1][5], tricky)
        self.assertIn("ünïcödé ✓", text)

    def test_formula_injection_escaping(self):
        dangerous = ["=2+2", "+cmd", "-cmd", "@SUM(A1)", "\t=2+2",
                     "\r=2+2", "\n=2+2", "  =2+2", " +cmd", "\tplain"]
        rows_in = [_row(cycle_id=f"c{i}", owner=value)
                   for i, value in enumerate(dangerous)]
        rows = _parse(journal_csv.journal_csv(rows_in,
                                              total=len(rows_in)))
        for value, parsed in zip(dangerous, rows[1:]):
            self.assertEqual(parsed[5], "'" + value, repr(value))
        # Ordinary values, including an inner '=', are untouched.
        rows = _parse(journal_csv.journal_csv(
            [_row(owner="a=b", cycle_id="x-1")], total=1))
        self.assertEqual(rows[1][5], "a=b")
        self.assertEqual(rows[1][0], "x-1")
        # A negative scan_count stays a number, not a formula cell.
        rows = _parse(journal_csv.journal_csv(
            [_row(scan_count=-3)], total=1))
        self.assertEqual(rows[1][2], "-3")

    def test_truncation_marker_only_when_truncated(self):
        text = journal_csv.journal_csv([_row()], total=7, limit=1)
        rows = _parse(text)
        self.assertEqual(len(rows), 3)
        self.assertEqual(
            rows[2],
            ["# truncated: showing 1 of 7 matching cycles (limit 1); "
             "narrow the state/window filters or raise the limit "
             "(max 500) for the rest"])
        complete = journal_csv.journal_csv([_row()], total=1, limit=1)
        self.assertNotIn("truncated", complete)
        empty = journal_csv.journal_csv([], total=0, limit=500)
        self.assertEqual(_parse(empty), [list(journal_csv.FIELDS)])

    def test_unfaithful_rows_reject_whole_export(self):
        for bad in ([_row(owner="bad\x00value")], [_row(owner=7)],
                    [_row(scan_count="3")], [_row(scan_count=True)],
                    [_row(state=5)], ["not-a-dict"]):
            with self.assertRaises(journal_csv.InvalidJournalExport,
                                   msg=repr(bad)):
                journal_csv.journal_csv(bad, total=1)
        with self.assertRaises(journal_csv.InvalidJournalExport):
            journal_csv.journal_csv("not-a-list", total=0)
        with self.assertRaises(journal_csv.InvalidJournalExport):
            journal_csv.journal_csv([_row()], total=0)


class TestRecentCyclesWithTotal(unittest.TestCase):
    def _db(self, folder):
        patchers = [patch.object(db, "DB_PATH",
                                 Path(folder) / "scanner.db"),
                    patch.object(db, "DATA_DIR", Path(folder))]
        for p in patchers:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in patchers])
        db.init_db()
        conn = sqlite3.connect(str(Path(folder) / "scanner.db"))
        for cycle_id, state, started in [
                ("c-old", "committed", NOW - timedelta(days=40)),
                ("c-week", "recovered_incomplete",
                 NOW - timedelta(days=6)),
                ("c-now", "recovered_incomplete", NOW)]:
            stamp = started.astimezone(timezone.utc).isoformat()
            conn.execute(
                "INSERT INTO scan_cycles(cycle_id,state,scan_count,"
                "started_utc,owner,heartbeat_utc) VALUES (?,?,1,?,?,?)",
                (cycle_id, state, stamp, "test", stamp))
        conn.commit()
        conn.close()

    def test_rows_and_total_share_filters(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            rows, total = db.recent_cycles_with_total(1)
            self.assertEqual([r["cycle_id"] for r in rows], ["c-now"])
            self.assertEqual(rows[0]["state"], "recovered_incomplete")
            self.assertEqual(total, 3)
            rows, total = db.recent_cycles_with_total(
                500, state="recovered_incomplete")
            self.assertEqual(total, 2)
            self.assertEqual(len(rows), 2)
            since = (NOW - timedelta(days=7)).isoformat()
            rows, total = db.recent_cycles_with_total(
                1, state="recovered_incomplete", since_utc=since)
            self.assertEqual(total, 2)
            self.assertEqual(len(rows), 1)
            with self.assertRaises(ValueError):
                db.recent_cycles_with_total(1, state="bogus")
            with self.assertRaises(ValueError):
                db.recent_cycles_with_total(1, since_utc="junk")


class TestCyclesRouteCsv(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        cls.client = server.app.test_client()

    def _get(self, query, rows=None, total=None):
        calls = []
        page_rows = [_row()] if rows is None else rows
        page_total = len(page_rows) if total is None else total

        def fake_page(limit=20, state=None, since_utc=None, offset=0):
            calls.append(("page", limit, state, since_utc))
            return page_rows, page_total

        def fake_recent(limit=20, state=None, since_utc=None, offset=0):
            calls.append(("recent", limit, state, since_utc))
            # total/by_state return added v2.5.152 Bundle C
            return page_rows, page_total, {"committed": 1, "committed_after_recovery": 0, "recovered_incomplete": 0, "staged": 0, "other": 0}

        with patch.object(self.server, "DB_AVAILABLE", True), \
                patch.object(self.server, "recent_cycles_with_total",
                             fake_page), \
                patch.object(self.server, "recent_cycles_with_summary",
                             fake_recent):
            resp = self.client.get(f"/api/system/cycles{query}")
        return resp, calls

    def test_route_count_now_36(self):
        # v2.5.153 Bundle B added GET /api/webhook/outcomes.
        rules = [r for r in self.server.app.url_map.iter_rules()
                 if r.endpoint != "static"]
        self.assertEqual(len(rules), 36)

    def test_csv_headers_filename_and_body(self):
        resp, calls = self._get("?format=csv", total=9)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.mimetype, "text/csv")
        self.assertIn("charset=utf-8", resp.content_type)
        disposition = resp.headers["Content-Disposition"]
        self.assertRegex(
            disposition,
            r"^attachment; filename=xauusd_scan_journal_\d{8}\.csv$")
        self.assertEqual(resp.headers["Cache-Control"], "no-store")
        self.assertEqual(resp.headers["X-Content-Type-Options"],
                         "nosniff")
        self.assertEqual(resp.headers["X-Journal-Total"], "9")
        self.assertEqual(resp.headers["X-Journal-Returned"], "1")
        self.assertEqual(resp.headers["X-Journal-Truncated"], "true")
        rows = _parse(resp.get_data(as_text=True))
        self.assertEqual(rows[0], list(journal_csv.FIELDS))
        self.assertEqual(rows[1][1], "recovered_incomplete")
        self.assertIn("# truncated: showing 1 of 9", rows[2][0])
        # Default limit is the JSON default, applied to the page read.
        self.assertEqual(calls, [("page", 20, None, None)])

    def test_csv_complete_export_says_not_truncated(self):
        resp, _ = self._get("?format=csv&limit=500")
        self.assertEqual(resp.headers["X-Journal-Truncated"], "false")
        self.assertNotIn("truncated", resp.get_data(as_text=True))

    def test_csv_filters_and_limit_cap_applied(self):
        before = datetime.now(timezone.utc)
        resp, calls = self._get(
            "?format=csv&state=staged&window=24h&limit=9999")
        self.assertEqual(resp.status_code, 200)
        kind, limit, state, since = calls[0]
        self.assertEqual((kind, limit, state), ("page", 500, "staged"))
        bound = datetime.fromisoformat(since)
        self.assertLessEqual(before - timedelta(hours=24), bound)
        self.assertLessEqual(
            bound, datetime.now(timezone.utc) - timedelta(hours=24))

    def test_bad_format_and_filters_are_400_never_fallback(self):
        for query in ("?format=", "?format=CSV", "?format=Csv",
                      "?format=xml", "?format= csv", "?format=csv%00",
                      "?format=csv&format=json",
                      "?format=json&format=json",
                      "?format=csv&state=", "?format=csv&state=bogus",
                      "?format=csv&state=staged&state=committed",
                      "?format=csv&window=", "?format=csv&window=1d",
                      "?format=csv&window=7d&window=24h",
                      "?format=csv&limit=", "?format=csv&limit=0",
                      "?format=csv&limit=abc", "?format=csv&limit=-1",
                      "?format=csv&limit=5&limit=6",
                      "?format=json&state=bogus"):
            resp, calls = self._get(query)
            self.assertEqual(resp.status_code, 400, query)
            self.assertEqual(calls, [], query)
            self.assertNotEqual(resp.mimetype, "text/csv", query)
        resp, _ = self._get("?format=xml")
        self.assertEqual(resp.get_json()["allowed_formats"],
                         ["json", "csv"])

    def test_json_unchanged_with_and_without_format(self):
        plain, plain_calls = self._get("")
        explicit, explicit_calls = self._get("?format=json")
        self.assertEqual(plain.status_code, 200)
        self.assertEqual(explicit.status_code, 200)
        self.assertEqual(plain.mimetype, "application/json")
        self.assertEqual(explicit.mimetype, "application/json")
        plain_payload = plain.get_json()
        explicit_payload = explicit.get_json()
        plain_payload.pop("generated_at")
        explicit_payload.pop("generated_at")
        self.assertEqual(plain_payload, explicit_payload)
        # total/summary keys added v2.5.152 Bundle C
        self.assertEqual(set(plain_payload),
                         {"cycles", "count", "total", "summary",
                          "filter", "lease_seconds"})
        self.assertEqual(plain_payload["filter"],
                         {"state": None, "limit": 20, "offset": 0,
                          "window": None,
                          "since_utc": None,
                          # v2.5.155 Bundle A (audit M1): the
                          # filter echo now carries trends.
                          "trends": False})
        self.assertEqual(plain_calls, explicit_calls)
        self.assertEqual(plain_calls[0][0], "recent")

    def test_unfaithful_row_is_422_and_no_csv(self):
        resp, _ = self._get("?format=csv",
                            rows=[_row(owner="bad\x00value")])
        self.assertEqual(resp.status_code, 422)
        self.assertNotEqual(resp.mimetype, "text/csv")
        self.assertIn("No CSV was produced", resp.get_json()["error"])


class TestBundleCPanelAndDocs(unittest.TestCase):
    def test_panel_download_carries_current_filters(self):
        html = (ROOT / "dashboard.html").read_text(encoding="utf-8")
        self.assertIn('id="journal-download"', html)
        self.assertIn("Download CSV", html)
        self.assertIn("up to 500 cycles matching the current filters",
                      html)
        self.assertIn("truncation is marked in the file", html)
        js = (ROOT / "static" / "journal_panel.js").read_text(
            encoding="utf-8")
        self.assertIn("buildCyclesCsvUrl", js)
        self.assertIn("params.set('format','csv')", js)
        self.assertIn("syncDownload", js)
        # Re-pointed on chip change, not only after a refresh lands.
        # v2.5.158 Bundle B: a chip change also resets paging to
        # the first page before re-pointing the download.
        # v2.5.160 Bundle A: a chip change also clears the pinned
        # window bound, so the next first page resolves fresh.
        self.assertIn("filterState=value;journalExpanded=false;"
                      "journalOffset=0;pinnedSinceUtc=null;"
                      "syncDownload();", js)
        self.assertIn("filterWindow=value;journalExpanded=false;"
                      "journalOffset=0;pinnedSinceUtc=null;"
                      "syncDownload();", js)

    def test_docs_export_and_window_parity(self):
        docs = (ROOT / "DOCS.html").read_text(encoding="utf-8")
        self.assertIn("format=csv", docs)
        self.assertIn("# truncated:", docs)
        self.assertIn("never upgraded", docs)
        # Digest/journal vocabulary parity: same spellings and the
        # same started_utc bound, journal fixed vs digest flexible.
        self.assertIn("same window vocabulary", docs)
        self.assertIn("24h", docs)
        self.assertIn("started_utc", docs)
        # The repo root README does not ship in the slim zip;
        # skip only that assertion from an extracted package
        # (same convention as the v2.5.150 Bundle B/D guards).
        root_readme = ROOT.parent / "README.md"
        if root_readme.is_file():
            self.assertIn(
                "CSV", root_readme.read_text(encoding="utf-8"))
        index = (ROOT / "tests" / "INDEX.md").read_text(
            encoding="utf-8")
        self.assertIn("test_v25151_bundle_c.py", index)


if __name__ == "__main__":
    unittest.main()
