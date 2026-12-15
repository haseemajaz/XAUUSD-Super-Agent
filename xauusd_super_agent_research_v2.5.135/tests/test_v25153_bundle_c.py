"""v2.5.153 Bundle C — journal trends/streaks + cycle retention (audit §6 C, F3/F4).

- journal_trends(): per-window current-vs-prior by_state counts for
  every served window plus the current ready/withheld streaks,
  computed from the existing journal rows (read-only, no schema
  change). Same honesty rules as the by_state summary: unknown
  states count under "other", future-dated and unparseable rows
  are in no window and no streak and are reported as excluded.
- Retention: database.prune_scan_cycles + TradeLedger.prune_cycles,
  bounded and opt-in (default 90d, floored at the 30d longest
  served window). Only terminal-state rows with a parseable start
  before the cutoff are deleted; staged rows (a live annotation
  survives), future-dated and unparseable rows never are. The
  doctor's journal line gains the oldest cycle's age, so a prune
  is observable, and --prune-journal-days is the explicit opt-in
  that runs it in both stores; the default doctor run deletes
  nothing. The cycles route carries summary.trends (failure-
  isolated to null), and the panel renders it via trendLine.
"""
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import database as db
import doctor_cli
import trade_ledger as tl
from trade_ledger import TradeLedger

ROOT = Path(__file__).resolve().parents[1]
TMP = str(Path.home() / "workspace" / ".tmp-v25153" / "work")
NOW = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)


def setUpModule():
    Path(TMP).mkdir(parents=True, exist_ok=True)


def _stamp(moment):
    return moment.astimezone(timezone.utc).isoformat()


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
        for row in rows:
            cycle_id, state, started = row[:3]
            heartbeat = row[3] if len(row) > 3 else started
            conn.execute(
                "INSERT INTO scan_cycles(cycle_id,state,scan_count,"
                "started_utc,owner,heartbeat_utc) "
                "VALUES (?,?,1,?,?,?)",
                (cycle_id, state, started, "test", heartbeat))
        conn.commit()
        conn.close()

    def _states(self, folder):
        conn = sqlite3.connect(str(Path(folder) / "scanner.db"))
        rows = conn.execute(
            "SELECT cycle_id,state FROM scan_cycles").fetchall()
        conn.close()
        return {cycle_id: state for cycle_id, state in rows}


class TrendsTests(_DbCase):
    def _seed_trend_mix(self, folder):
        # Inserted oldest first; the streak walk is newest first.
        self._seed(folder, [
            ("a-old40", "committed", _stamp(NOW - timedelta(days=40))),
            ("a-old20", "committed_after_recovery",
             _stamp(NOW - timedelta(days=20))),
            ("a-old8", "committed", _stamp(NOW - timedelta(days=8))),
            ("a-old3", "committed", _stamp(NOW - timedelta(days=3))),
            ("a-prior-staged", "staged",
             _stamp(NOW - timedelta(hours=30))),
            ("a-prior-committed", "committed",
             _stamp(NOW - timedelta(hours=25))),
            ("a-rec", "recovered_incomplete",
             _stamp(NOW - timedelta(hours=5))),
            ("a-staged", "staged", _stamp(NOW - timedelta(hours=4))),
            ("a-car", "committed_after_recovery",
             _stamp(NOW - timedelta(hours=3))),
            ("a-c2", "committed", _stamp(NOW - timedelta(hours=2))),
            ("a-c1", "committed", _stamp(NOW - timedelta(hours=1))),
            ("a-future", "staged", _stamp(NOW + timedelta(days=1))),
            ("a-garbage", "committed", "zzz"),
        ])

    def test_current_vs_prior_windows_and_ready_streak(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed_trend_mix(folder)
            trends = db.journal_trends(now=NOW)
            windows = trends["windows"]
            self.assertEqual(windows["24h"]["current_total"], 5)
            self.assertEqual(windows["24h"]["current"], {
                "committed": 2, "committed_after_recovery": 1,
                "recovered_incomplete": 1, "staged": 1, "other": 0})
            self.assertEqual(windows["24h"]["prior_total"], 2)
            self.assertEqual(windows["24h"]["prior"], {
                "committed": 1, "committed_after_recovery": 0,
                "recovered_incomplete": 0, "staged": 1, "other": 0})
            self.assertEqual(windows["7d"]["current_total"], 8)
            self.assertEqual(windows["7d"]["current"]["committed"], 4)
            self.assertEqual(windows["7d"]["prior_total"], 1)
            self.assertEqual(windows["7d"]["prior"]["committed"], 1)
            self.assertEqual(windows["30d"]["current_total"], 10)
            self.assertEqual(
                windows["30d"]["current"]["committed_after_recovery"],
                2)
            self.assertEqual(windows["30d"]["prior_total"], 1)
            self.assertEqual(windows["30d"]["prior"]["committed"], 1)
            # Newest parseable rows: committed, committed,
            # committed_after_recovery, then staged breaks the run.
            # The future row is skipped, not a run-breaker.
            self.assertEqual(trends["streaks"],
                             {"ready": 3, "withheld": 0})
            # v2.5.154 Bundle A: excluded counts only the
            # future-dated rows the bounded read sees — the
            # unparseable row is outside the julianday prefilter
            # and is no longer counted one by one.
            self.assertEqual(trends["excluded"], 1)

    def test_withheld_streak_and_unknown_state_breaks_run(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed(folder, [
                ("w-base", "committed",
                 _stamp(NOW - timedelta(days=2))),
                ("w-rec", "recovered_incomplete",
                 _stamp(NOW - timedelta(hours=3))),
                ("w-s2", "staged", _stamp(NOW - timedelta(hours=2))),
                ("w-s1", "staged", _stamp(NOW - timedelta(hours=1))),
            ])
            trends = db.journal_trends(now=NOW)
            self.assertEqual(trends["streaks"],
                             {"ready": 0, "withheld": 3})
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed(folder, [
                ("u-base", "committed",
                 _stamp(NOW - timedelta(hours=2))),
                ("u-unknown", "planted-state",
                 _stamp(NOW - timedelta(hours=1))),
            ])
            trends = db.journal_trends(now=NOW)
            # The newest parseable row is an unknown state: no
            # continuity can be claimed through it, so both runs
            # are zero — but the window still counts it as other.
            self.assertEqual(trends["streaks"],
                             {"ready": 0, "withheld": 0})
            self.assertEqual(trends["windows"]["24h"]["current"], {
                "committed": 1, "committed_after_recovery": 0,
                "recovered_incomplete": 0, "staged": 0, "other": 1})

    def test_empty_journal_zero_filled_and_naive_now_rejected(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            trends = db.journal_trends(now=NOW)
            for window in trends["windows"].values():
                self.assertEqual(window["current_total"], 0)
                self.assertEqual(window["prior_total"], 0)
                self.assertEqual(window["current"], {
                    "committed": 0, "committed_after_recovery": 0,
                    "recovered_incomplete": 0, "staged": 0,
                    "other": 0})
            self.assertEqual(trends["streaks"],
                             {"ready": 0, "withheld": 0})
            self.assertEqual(trends["excluded"], 0)
            with self.assertRaises(ValueError):
                db.journal_trends(now=NOW.replace(tzinfo=None))


class PruneTests(_DbCase):
    def _seed_prune_mix(self, folder):
        self._seed(folder, [
            ("old-del", "committed",
             _stamp(NOW - timedelta(days=100))),
            ("old-del2", "committed_after_recovery",
             _stamp(NOW - timedelta(days=100))),
            ("old-del3", "recovered_incomplete",
             _stamp(NOW - timedelta(days=100))),
            # Live annotation: started 100 days ago, but the
            # heartbeat is fresh — an in-flight cycle, not history.
            ("live-staged", "staged",
             _stamp(NOW - timedelta(days=100)), _stamp(NOW)),
            # Stale staged row: never deleted either — only the
            # recovery pass may annotate it, never the prune.
            ("stale-staged", "staged",
             _stamp(NOW - timedelta(days=100))),
            ("keep-recent", "committed",
             _stamp(NOW - timedelta(hours=1))),
            ("keep-boundary", "committed",
             _stamp(NOW - timedelta(days=90))),
            ("del-91", "committed",
             _stamp(NOW - timedelta(days=91))),
            ("keep-future", "committed",
             _stamp(NOW + timedelta(days=1))),
            ("keep-garbage", "committed", "zzz"),
        ])

    def test_prune_deletes_only_old_terminal_parseable_rows(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed_prune_mix(folder)
            report = db.prune_scan_cycles(retention_days=90, now=NOW)
            self.assertEqual(report["deleted"], 4)
            self.assertEqual(report["retained"], 6)
            self.assertEqual(report["skipped_staged"], 2)
            self.assertEqual(report["skipped_unparseable_or_future"], 2)
            self.assertEqual(report["retention_days"], 90)
            self.assertEqual(report["requested_retention_days"], 90)
            self.assertEqual(report["cutoff_utc"],
                             _stamp(NOW - timedelta(days=90)))
            self.assertEqual(report["total"], 10)
            remaining = self._states(folder)
            for gone in ("old-del", "old-del2", "old-del3", "del-91"):
                self.assertNotIn(gone, remaining)
            for kept in ("live-staged", "stale-staged", "keep-recent",
                         "keep-boundary", "keep-future", "keep-garbage"):
                self.assertIn(kept, remaining)
            # Idempotent: a second prune deletes nothing.
            self.assertEqual(
                db.prune_scan_cycles(retention_days=90, now=NOW)
                ["deleted"], 0)

    def test_retention_floored_at_longest_served_window(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed(folder, [
                ("old40", "committed",
                 _stamp(NOW - timedelta(days=40))),
                ("young20", "committed",
                 _stamp(NOW - timedelta(days=20))),
            ])
            report = db.prune_scan_cycles(retention_days=7, now=NOW)
            # 7 days was requested, but no row inside any served
            # window (longest 30d) may be pruned: effective 30.
            self.assertEqual(report["requested_retention_days"], 7)
            self.assertEqual(report["retention_days"], 30)
            self.assertEqual(report["deleted"], 1)
            self.assertNotIn("old40", self._states(folder))
            self.assertIn("young20", self._states(folder))

    def test_retention_validation(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            for bad in (0, -5, "90", 90.5, True, None):
                with self.assertRaises(ValueError, msg=repr(bad)):
                    db.prune_scan_cycles(retention_days=bad, now=NOW)
            with self.assertRaises(ValueError):
                db.prune_scan_cycles(retention_days=90,
                                     now=NOW.replace(tzinfo=None))


class LedgerPruneParityTests(unittest.TestCase):
    def test_constants_pinned_equal_across_stores(self):
        self.assertEqual(db.DEFAULT_JOURNAL_RETENTION_DAYS,
                         tl.DEFAULT_JOURNAL_RETENTION_DAYS)
        self.assertEqual(db.JOURNAL_LONGEST_WINDOW.days,
                         tl.JOURNAL_RETENTION_FLOOR_DAYS)
        self.assertEqual(db.DEFAULT_JOURNAL_RETENTION_DAYS, 90)
        self.assertEqual(db.JOURNAL_LONGEST_WINDOW.days, 30)

    def test_same_rows_same_report_in_both_stores(self):
        rows = [
            ("old-del", "committed",
             _stamp(NOW - timedelta(days=100))),
            ("old-rec", "recovered_incomplete",
             _stamp(NOW - timedelta(days=100))),
            ("live-staged", "staged",
             _stamp(NOW - timedelta(days=100))),
            ("keep-recent", "committed",
             _stamp(NOW - timedelta(hours=1))),
            ("keep-future", "committed",
             _stamp(NOW + timedelta(days=1))),
            ("keep-garbage", "committed", "zzz"),
        ]
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            folder = Path(folder)
            research = folder / "research"
            research.mkdir()
            patchers = [patch.object(db, "DB_PATH",
                                     research / "scanner.db"),
                        patch.object(db, "DATA_DIR", research)]
            for patcher in patchers:
                patcher.start()
            self.addCleanup(lambda: [p.stop() for p in patchers])
            db.init_db()
            conn = sqlite3.connect(str(research / "scanner.db"))
            for cycle_id, state, started in rows:
                conn.execute(
                    "INSERT INTO scan_cycles(cycle_id,state,"
                    "scan_count,started_utc,owner,heartbeat_utc) "
                    "VALUES (?,?,1,?,?,?)",
                    (cycle_id, state, started, "test", started))
            conn.commit()
            conn.close()
            research_report = db.prune_scan_cycles(
                retention_days=90, now=NOW)
            store = TradeLedger(str(folder / "super_agent.db"))
            try:
                for cycle_id, state, started in rows:
                    store.db.execute(
                        "INSERT INTO scan_cycles(cycle_id,state,"
                        "scan_count,started_utc,owner,heartbeat_utc)"
                        " VALUES (?,?,1,?,?,?)",
                        (cycle_id, state, started, "test", started))
                store.db.commit()
                ledger_report = store.prune_cycles(
                    retention_days=90, now=NOW)
            finally:
                store.close()
            self.assertEqual(research_report, ledger_report)
            self.assertEqual(ledger_report["deleted"], 2)
            self.assertEqual(ledger_report["skipped_staged"], 1)
            check = sqlite3.connect(str(folder / "super_agent.db"))
            left = {row[0] for row in check.execute(
                "SELECT cycle_id FROM scan_cycles").fetchall()}
            check.close()
            self.assertEqual(left, {"live-staged", "keep-recent",
                                    "keep-future", "keep-garbage"})


class RouteTrendsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        cls.client = server.app.test_client()

    def setUp(self):
        # v2.5.155 Bundle A (audit M1): trends is cached for one
        # poll interval, so each test starts from an empty cache
        # — a payload cached by an earlier test must not answer
        # a request whose journal_trends is patched differently.
        self.server._reset_trends_cache()

    def test_payload_carries_trends(self):
        canned = {"windows": {"24h": {"current_total": 3,
                                       "prior_total": 1}},
                  "streaks": {"ready": 3, "withheld": 0},
                  "excluded": 0}
        # offset kwarg added v2.5.158 B.
        fake = lambda limit=20, state=None, since_utc=None, offset=0: (
            [{"cycle_id": "x", "state": "committed"}], 1,
            {"committed": 1, "committed_after_recovery": 0,
             "recovered_incomplete": 0, "staged": 0, "other": 0})
        with patch.object(self.server, "DB_AVAILABLE", True), \
                patch.object(self.server,
                             "recent_cycles_with_summary", fake), \
                patch.object(self.server, "journal_trends",
                             lambda: canned):
            # v2.5.155 Bundle A (audit M1): trends is computed
            # only when asked — the request asks with ?trends=1.
            resp = self.client.get("/api/system/cycles?trends=1")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()["summary"]["trends"], canned)

    def test_trends_failure_isolated_to_null(self):
        fake = lambda limit=20, state=None, since_utc=None, offset=0: (
            [{"cycle_id": "x", "state": "committed"}], 1,
            {"committed": 1, "committed_after_recovery": 0,
             "recovered_incomplete": 0, "staged": 0, "other": 0})

        def boom():
            raise RuntimeError("journal unreadable")

        with patch.object(self.server, "DB_AVAILABLE", True), \
                patch.object(self.server,
                             "recent_cycles_with_summary", fake), \
                patch.object(self.server, "journal_trends", boom):
            # v2.5.155 Bundle A (audit M1): as above — the
            # request asks with ?trends=1, so the failure is
            # exercised and isolated to null.
            resp = self.client.get("/api/system/cycles?trends=1")
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertIsNone(payload["summary"]["trends"])
        self.assertEqual(payload["total"], 1)

    def test_routes_still_36(self):
        rules = [r for r in self.server.app.url_map.iter_rules()
                 if r.endpoint != "static"]
        self.assertEqual(len(rules), 36)


class DoctorJournalTests(_DbCase):
    def test_oldest_cycle_age_reported(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seed(folder, [
                ("c1", "committed", _stamp(NOW - timedelta(days=5))),
                ("c2", "staged", _stamp(NOW - timedelta(hours=2))),
            ])
            line = doctor_cli.check_journal(folder, now=NOW)
            self.assertEqual(line["status"], doctor_cli.PASS)
            self.assertIn("oldest cycle started 5d ago",
                          line["detail"])
            self.assertIn("oldest staged cycle started 2h ago",
                          line["detail"])

    def test_oldest_unavailable_when_no_parseable_stamp(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seed(folder, [("c1", "committed", "zzz")])
            line = doctor_cli.check_journal(folder, now=NOW)
            self.assertIn("oldest cycle start unavailable",
                          line["detail"])

    def test_default_run_deletes_nothing(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seed(folder, [
                ("old", "committed",
                 _stamp(NOW - timedelta(days=100))),
            ])
            before = self._states(folder)
            out = StringIO()
            with redirect_stdout(out):
                code = doctor_cli.main(["--data-dir", folder,
                                        "--port", "0"])
            self.assertEqual(code, 0)
            self.assertNotIn("prune:", out.getvalue())
            self.assertEqual(self._states(folder), before)

    def test_prune_flag_prunes_both_stores_and_reports(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            folder = Path(folder)
            self._seed(folder, [
                ("old", "committed",
                 _stamp(NOW - timedelta(days=100))),
                ("live-staged", "staged",
                 _stamp(NOW - timedelta(days=100)), _stamp(NOW)),
                ("keep", "committed",
                 _stamp(NOW - timedelta(hours=1))),
            ])
            store = TradeLedger(str(folder / "super_agent.db"))
            try:
                for cycle_id, state, started in [
                        ("old", "committed",
                         _stamp(NOW - timedelta(days=100))),
                        ("keep", "committed",
                         _stamp(NOW - timedelta(hours=1)))]:
                    store.db.execute(
                        "INSERT INTO scan_cycles(cycle_id,state,"
                        "scan_count,started_utc,owner,heartbeat_utc)"
                        " VALUES (?,?,1,?,?,?)",
                        (cycle_id, state, started, "test", started))
                store.db.commit()
            finally:
                store.close()
            out = StringIO()
            with redirect_stdout(out):
                code = doctor_cli.main([
                    "--data-dir", str(folder), "--port", "0",
                    "--prune-journal-days", "90"])
            self.assertEqual(code, 0)
            text = out.getvalue()
            self.assertIn("prune: research journal: deleted 1 cycles",
                          text)
            self.assertIn("prune: ledger journal: deleted 1 cycles",
                          text)
            self.assertIn("retention 90d", text)
            remaining = self._states(folder)
            self.assertNotIn("old", remaining)
            # The live annotation survives the doctor prune too.
            self.assertIn("live-staged", remaining)
            self.assertIn("keep", remaining)
            check = sqlite3.connect(str(folder / "super_agent.db"))
            left = {row[0] for row in check.execute(
                "SELECT cycle_id FROM scan_cycles").fetchall()}
            check.close()
            self.assertEqual(left, {"keep"})

    def test_prune_flag_missing_databases_reports_nothing(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            out = StringIO()
            with redirect_stdout(out):
                code = doctor_cli.main([
                    "--data-dir", folder, "--port", "0",
                    "--prune-journal-days"])
            self.assertEqual(code, 0)
            self.assertIn("no scanner.db yet, nothing pruned",
                          out.getvalue())
            self.assertIn("no super_agent.db yet, nothing pruned",
                          out.getvalue())
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_prune_flag_rejects_zero_days(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            with self.assertRaises(SystemExit):
                doctor_cli.main(["--data-dir", folder, "--port", "0",
                                 "--prune-journal-days", "0"])


class PanelAndDocsTests(unittest.TestCase):
    def test_panel_trend_line_wiring(self):
        js = (ROOT / "static" / "journal_panel.js").read_text(
            encoding="utf-8")
        self.assertIn("trendLine", js)
        self.assertIn("Trends (each window vs the prior window",
                      js)
        # v2.5.154 Bundle A: the run label is chosen from the
        # streak's age — "Current run" for a fresh run, "Latest
        # run" for one over a day old — so the literal with its
        # colon is built at render time, not in the source.
        self.assertIn("Current run", js)
        self.assertIn("Latest run", js)
        self.assertIn("streak_newest_age_seconds", js)
        # v2.5.155 Bundle A (audit M1): the panel renders the
        # last fetched aggregate — it asks for trends only every
        # fourth refresh, so the line is kept between fetches
        # instead of flickering in and out.
        self.assertIn("trendLine(lastTrends)", js)
        self.assertNotIn("innerHTML", js)

    def test_docs_explain_trends_retention_and_prune_flag(self):
        docs = (ROOT / "DOCS.html").read_text(encoding="utf-8")
        self.assertIn("Trends and streaks", docs)
        self.assertIn("summary.trends", docs)
        self.assertIn("Retention", docs)
        self.assertIn("--prune-journal-days", docs)
        self.assertIn("oldest cycle", docs)
        index = (ROOT / "tests" / "INDEX.md").read_text(
            encoding="utf-8")
        self.assertIn("test_v25153_bundle_c.py", index)


if __name__ == "__main__":
    unittest.main()
