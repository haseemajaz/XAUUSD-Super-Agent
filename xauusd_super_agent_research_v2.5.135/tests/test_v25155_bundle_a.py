"""v2.5.155 Bundle A — honesty + cost (audit §6 A, M1/L1/L2/I2/I3).

- M1: the trends aggregation still full-scans in SQLite
  (julianday() defeats any plain index; no schema change this
  cycle), so the cycles route no longer pays it on every poll:
  summary.trends is computed only when asked (?trends=1) and
  the computed payload is cached server-side for one poll
  interval (30s). The cost regression test seeds a 10,000-row
  journal and asserts the default poll executes no trends
  query at all, while two asked polls execute exactly one —
  the saving comes from not running the scan, not from an
  index (EXPLAIN QUERY PLAN still reports SCAN).
- L1: the flaky arrival-order assertion in
  test_v25146_bundle_a.py now asserts the multiset
  (assertCountEqual) instead of the ordered list.
- L2: the excluded-row wording names its bounded-read scope
  ("excluded from trends within the served windows") in the
  panel and the digest.
- I2: a run with no streak age renders no line in the panel
  and "unavailable" in the digest — never "Current run".
- I3: the streak walk is time-ordered (started_utc DESC,
  rowid DESC tiebreak) instead of rowid-ordered, so an
  out-of-order insert cannot invert the reported run.

Deliberate logged seam changes in earlier per-release files
(INDEX.md convention): the v2.5.152 route fake now resets the
trends cache per request and its trends assertion asks
?trends=1; the v2.5.153 RouteTrendsTests ask ?trends=1 and
reset the cache in setUp, and its panel wiring test now
asserts trendLine(lastTrends); the v2.5.154 digest test
asserts the new excluded wording; the panel Node tests carry
an age on run payloads (a run with no age now renders no line).
The filter echo gains "trends", so the v2.5.149 and v2.5.151
exact-filter assertions expect it, and the v2.5.150 panel
wiring test expects the four-argument buildCyclesUrl call.
"""
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import database as db
import digest_cli

ROOT = Path(__file__).resolve().parents[1]
TMP = str(Path.home() / "workspace" / ".tmp-v25155" / "a" / "work")
NOW = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)


def setUpModule():
    Path(TMP).mkdir(parents=True, exist_ok=True)


def _stamp(moment):
    return moment.astimezone(timezone.utc).isoformat()


def _windows(current=1, prior=0):
    # v2.5.155 Bundle C: the digest renders the ready/withheld
    # split from each window's by-state bucket, so a canned
    # payload needs the bucket — committed carries the total,
    # the other buckets are zero.
    def _bucket(total):
        return {"committed": total,
                "committed_after_recovery": 0,
                "recovered_incomplete": 0,
                "staged": 0, "other": 0}

    def _window(cur, pri):
        return {"current_total": cur, "prior_total": pri,
                "current": _bucket(cur), "prior": _bucket(pri)}
    return {"24h": _window(current, prior),
            "7d": _window(current, prior),
            "30d": _window(current, prior)}


class _DbCase(unittest.TestCase):
    def _db(self, folder):
        patchers = [patch.object(db, "DB_PATH",
                                 Path(folder) / "scanner.db"),
                    patch.object(db, "DATA_DIR", Path(folder))]
        for patcher in patchers:
            patcher.start()
        self.addCleanup(lambda: [p.stop() for p in patchers])
        db.init_db()

    def _seed(self, folder, rows, filename="scanner.db"):
        conn = sqlite3.connect(str(Path(folder) / filename))
        conn.execute(
            "CREATE TABLE IF NOT EXISTS scan_cycles ("
            "cycle_id TEXT PRIMARY KEY, state TEXT NOT NULL "
            "DEFAULT 'staged', scan_count INTEGER NOT NULL "
            "DEFAULT 0, started_utc TEXT NOT NULL DEFAULT '', "
            "committed_utc TEXT NOT NULL DEFAULT '', owner TEXT "
            "NOT NULL DEFAULT '', heartbeat_utc TEXT NOT NULL "
            "DEFAULT '')")
        params = []
        for row in rows:
            cycle_id, state, started = row[:3]
            heartbeat = row[3] if len(row) > 3 else started
            params.append((cycle_id, state, started, "test",
                           heartbeat))
        conn.executemany(
            "INSERT INTO scan_cycles(cycle_id,state,scan_count,"
            "started_utc,owner,heartbeat_utc) "
            "VALUES (?,?,1,?,?,?)",
            params)
        conn.commit()
        conn.close()


class _RouteCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        cls.client = server.app.test_client()

    def setUp(self):
        self.server._reset_trends_cache()


class TrendsOnDemandTests(_RouteCase):
    def _counting(self, payload):
        calls = []

        def counting():
            calls.append(1)
            return dict(payload)

        return counting, calls

    def test_default_call_computes_no_trends(self):
        canned = {"windows": _windows(), "streaks": {"ready": 1,
                                                      "withheld": 0},
                  "streak_newest_age_seconds": 60,
                  "excluded": 0,
                  "generated_at": NOW.isoformat()}
        counting, calls = self._counting(canned)
        fake_summary = lambda *a, **k: ([], 0, {})
        with patch.object(self.server, "DB_AVAILABLE", True), \
                patch.object(self.server,
                             "recent_cycles_with_summary",
                             fake_summary), \
                patch.object(self.server, "journal_trends",
                             counting):
            resp = self.client.get("/api/system/cycles")
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertIsNone(payload["summary"]["trends"])
        self.assertEqual(calls, [])
        self.assertIs(payload["filter"]["trends"], False)

    def test_asked_twice_served_once_from_cache(self):
        canned = {"windows": _windows(), "streaks": {"ready": 1,
                                                      "withheld": 0},
                  "streak_newest_age_seconds": 60,
                  "excluded": 0,
                  "generated_at": NOW.isoformat()}
        counting, calls = self._counting(canned)
        fake = lambda limit=20, state=None, since_utc=None, offset=0: (
            [], 0, {})
        with patch.object(self.server, "DB_AVAILABLE", True), \
                patch.object(self.server,
                             "recent_cycles_with_summary", fake), \
                patch.object(self.server, "journal_trends",
                             counting):
            first = self.client.get("/api/system/cycles?trends=1")
            second = self.client.get("/api/system/cycles?trends=1")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.get_json()["summary"]["trends"],
                         canned)
        self.assertEqual(second.get_json()["summary"]["trends"],
                         canned)
        self.assertEqual(
            first.get_json()["summary"]["trends"]["generated_at"],
            second.get_json()["summary"]["trends"]
            ["generated_at"])
        self.assertEqual(len(calls), 1)
        self.assertIs(first.get_json()["filter"]["trends"], True)

    def test_cache_reset_recomputes(self):
        canned = {"windows": _windows(), "streaks": {"ready": 0,
                                                      "withheld": 0},
                  "streak_newest_age_seconds": None,
                  "excluded": 0,
                  "generated_at": NOW.isoformat()}
        counting, calls = self._counting(canned)
        fake = lambda limit=20, state=None, since_utc=None, offset=0: (
            [], 0, {})
        with patch.object(self.server, "DB_AVAILABLE", True), \
                patch.object(self.server,
                             "recent_cycles_with_summary", fake), \
                patch.object(self.server, "journal_trends",
                             counting):
            self.client.get("/api/system/cycles?trends=1")
            self.server._reset_trends_cache()
            self.client.get("/api/system/cycles?trends=1")
        self.assertEqual(len(calls), 2)

    def test_failed_trends_read_is_not_cached(self):
        canned = {"windows": _windows(), "streaks": {"ready": 1,
                                                      "withheld": 0},
                  "streak_newest_age_seconds": 60,
                  "excluded": 0,
                  "generated_at": NOW.isoformat()}
        calls = []
        state = {"boom": True}

        def flaky():
            calls.append(1)
            if state["boom"]:
                state["boom"] = False
                raise RuntimeError("journal unreadable")
            return dict(canned)

        fake = lambda limit=20, state=None, since_utc=None, offset=0: (
            [], 0, {})
        with patch.object(self.server, "DB_AVAILABLE", True), \
                patch.object(self.server,
                             "recent_cycles_with_summary", fake), \
                patch.object(self.server, "journal_trends", flaky):
            first = self.client.get("/api/system/cycles?trends=1")
            second = self.client.get("/api/system/cycles?trends=1")
        self.assertIsNone(first.get_json()["summary"]["trends"])
        self.assertEqual(second.get_json()["summary"]["trends"],
                         canned)
        self.assertEqual(len(calls), 2)

    def test_trends_param_validation(self):
        fake = lambda limit=20, state=None, since_utc=None, offset=0: (
            [], 0, {})
        with patch.object(self.server, "DB_AVAILABLE", True), \
                patch.object(self.server,
                             "recent_cycles_with_summary", fake), \
                patch.object(self.server, "journal_trends",
                             lambda: {"windows": _windows(),
                                      "streaks": {"ready": 0,
                                                  "withheld": 0},
                                      "excluded": 0}):
            for bad in ("?trends=2", "?trends=", "?trends=true",
                        "?trends=1&trends=1", "?trends=yes"):
                resp = self.client.get(f"/api/system/cycles{bad}")
                self.assertEqual(resp.status_code, 400, bad)
            resp = self.client.get("/api/system/cycles?trends=0")
            self.assertEqual(resp.status_code, 200)
            self.assertIsNone(resp.get_json()["summary"]["trends"])
            self.assertIs(resp.get_json()["filter"]["trends"],
                          False)

    def test_trends_with_csv_is_400(self):
        with patch.object(self.server, "DB_AVAILABLE", True), \
                patch.object(self.server,
                             "recent_cycles_with_total",
                             lambda limit, state=None,
                             since_utc=None, offset=0: ([], 0)):
            resp = self.client.get(
                "/api/system/cycles?format=csv&trends=1")
            self.assertEqual(resp.status_code, 400)
            resp = self.client.get(
                "/api/system/cycles?format=csv&trends=0")
            self.assertEqual(resp.status_code, 200)


class TrendsCostRegressionTests(_DbCase, _RouteCase):
    def _seed_large(self, folder):
        # 10,000 old rows (outside every served window, so the
        # prefilter still scans them all) plus three recent
        # committed rows the windows tally.
        old = [("o-%05d" % i, "committed",
                _stamp(NOW - timedelta(days=100, minutes=i)))
               for i in range(10000)]
        recent = [("n-c3", "committed",
                   _stamp(NOW - timedelta(hours=3))),
                  ("n-c2", "committed",
                   _stamp(NOW - timedelta(hours=2))),
                  ("n-c1", "committed",
                   _stamp(NOW - timedelta(hours=1)))]
        self._seed(folder, old + recent)

    def _traced(self):
        seen = []
        real_connect = sqlite3.connect

        def traced_connect(*args, **kwargs):
            conn = real_connect(*args, **kwargs)
            conn.set_trace_callback(seen.append)
            return conn

        return seen, traced_connect

    @staticmethod
    def _trend_queries(seen):
        return [sql for sql in seen
                if "scan_cycles" in sql
                and "SELECT state,started_utc" in sql]

    def test_default_poll_executes_no_trends_query(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed_large(folder)
            seen, traced = self._traced()
            with patch.object(db.sqlite3, "connect", traced), \
                    patch.object(self.server, "DB_AVAILABLE",
                                 True):
                resp = self.client.get("/api/system/cycles")
            self.assertEqual(resp.status_code, 200)
            self.assertIsNone(
                resp.get_json()["summary"]["trends"])
            self.assertEqual(self._trend_queries(seen), [])

    def test_two_asked_polls_execute_one_trends_query(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed_large(folder)
            seen, traced = self._traced()
            with patch.object(db.sqlite3, "connect", traced), \
                    patch.object(self.server, "DB_AVAILABLE",
                                 True):
                first = self.client.get(
                    "/api/system/cycles?trends=1")
                second = self.client.get(
                    "/api/system/cycles?trends=1")
            self.assertEqual(first.status_code, 200)
            self.assertEqual(second.status_code, 200)
            self.assertEqual(len(self._trend_queries(seen)), 1)
            self.assertEqual(
                first.get_json()["summary"]["trends"],
                second.get_json()["summary"]["trends"])
            self.assertEqual(
                first.get_json()["summary"]["trends"]["streaks"],
                {"ready": 3, "withheld": 0})

    def test_underlying_trends_query_still_scans(self):
        # The saving is demand + cache, not an index: the
        # prefiltered query still scans the journal, so the
        # per-poll cost is gone only because the query no
        # longer runs per poll.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed_large(folder)
            clause, params = db._window_prefilter(
                "started_utc", NOW - 2 * db.JOURNAL_LONGEST_WINDOW,
                NOW)
            conn = sqlite3.connect(str(Path(folder) / "scanner.db"))
            plan = conn.execute(
                "EXPLAIN QUERY PLAN SELECT state,started_utc "
                "FROM scan_cycles WHERE " + clause
                + " ORDER BY started_utc DESC, rowid DESC",
                params).fetchall()
            conn.close()
            text = " ".join(str(row) for row in plan)
            self.assertIn("SCAN scan_cycles", text)


class StreakTimeOrderTests(_DbCase):
    def test_out_of_order_insert_reports_newest_run(self):
        # The audit's I3 probe: the newer committed row was
        # inserted BEFORE the older recovered_incomplete row.
        # Rowid order reported the withheld run; time order
        # reports the ready run the newest row belongs to.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed(folder, [
                ("n-new", "committed",
                 _stamp(NOW - timedelta(hours=1))),
                ("o-old", "recovered_incomplete",
                 _stamp(NOW - timedelta(hours=2))),
            ])
            trends = db.journal_trends(now=NOW)
            self.assertEqual(trends["streaks"],
                             {"ready": 1, "withheld": 0})
            self.assertEqual(
                trends["streak_newest_age_seconds"], 3600)

    def test_equal_timestamps_break_ties_by_insertion(self):
        # Two rows sharing a stamp: the walk order is
        # deterministic — the later-inserted row first.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed(folder, [
                ("t-first", "committed",
                 _stamp(NOW - timedelta(hours=1))),
                ("t-second", "recovered_incomplete",
                 _stamp(NOW - timedelta(hours=1))),
            ])
            trends = db.journal_trends(now=NOW)
            self.assertEqual(trends["streaks"],
                             {"ready": 0, "withheld": 1})


class DigestMissingAgeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=TMP)
        self.addCleanup(self._tmp.cleanup)
        self.folder = Path(self._tmp.name)
        patchers = [patch.object(db, "DB_PATH",
                                 self.folder / "scanner.db"),
                    patch.object(db, "DATA_DIR", self.folder),
                    patch.object(digest_cli, "DATA_DIR", self.folder)]
        for patcher in patchers:
            patcher.start()
        self.addCleanup(lambda: [p.stop() for p in patchers])
        db.init_db()
        conn = sqlite3.connect(str(self.folder / "scanner.db"))
        conn.execute(
            "INSERT INTO scan_cycles(cycle_id,state,scan_count,"
            "started_utc,owner,heartbeat_utc) "
            "VALUES (?,?,?,?,?,?)",
            ("d-c1", "committed", 1,
             _stamp(datetime.now(timezone.utc) - timedelta(hours=1)),
             "test",
             _stamp(datetime.now(timezone.utc) - timedelta(hours=1))))
        conn.commit()
        conn.close()

    def _render_with_trends(self, payload):
        with patch.object(db, "journal_trends",
                          lambda: payload):
            summary = digest_cli.collect(timedelta(days=7), "7d")
            return digest_cli.render_html(summary)

    def test_missing_age_with_run_is_unavailable(self):
        # A tampered/mismatched payload: a ready run with no
        # age must not render as "Current run".
        payload = {"windows": _windows(3, 0),
                   "streaks": {"ready": 2, "withheld": 0},
                   "excluded": 0,
                   "generated_at": NOW.isoformat()}
        rendered = self._render_with_trends(payload)
        self.assertIn("Journal trends unavailable in this digest",
                      rendered)
        self.assertNotIn("Current run: 2 ready", rendered)

    def test_missing_age_with_no_run_is_fine(self):
        payload = {"windows": _windows(3, 0),
                   "streaks": {"ready": 0, "withheld": 0},
                   "excluded": 0,
                   "generated_at": NOW.isoformat()}
        rendered = self._render_with_trends(payload)
        self.assertIn("No current run.", rendered)
        self.assertNotIn("unavailable in this digest", rendered)


class PanelSourceTests(unittest.TestCase):
    def test_panel_asks_trends_on_slower_cadence(self):
        js = (ROOT / "static" / "journal_panel.js").read_text(
            encoding="utf-8")
        self.assertIn("refreshCount%4===1", js)
        self.assertIn("lastTrends", js)
        self.assertIn("trends','1", js)
        self.assertIn("within the served windows", js)
        # The missing-age guard: a run with no age renders no
        # line, matching the comment the audit called out.
        self.assertIn("age===null", js)
        self.assertIn("missing or malformed age renders no line",
                      js)

    def test_docs_explain_trends_on_demand(self):
        docs = (ROOT / "DOCS.html").read_text(encoding="utf-8")
        self.assertIn("Trends and streaks", docs)
        self.assertIn("summary.trends", docs)
        self.assertIn("?trends=1", docs)
        self.assertIn("within the served windows", docs)


if __name__ == "__main__":
    unittest.main()
