"""v2.5.154 Bundle A — trends honesty + cost (audit §6 A, L1/L2).

- L1: the streak walk is bounded to the longest served window
  (30d): a journal whose newest row is 100 days old reports no
  streak (the audit's probe), and a run reaching back past 30d
  is capped there. ``streak_newest_age_seconds`` carries the age
  of the streak's newest row so the panel can say "Latest run"
  for a run that is no longer current.
- L2: journal_trends() SQL-prefilters to 2x the longest window
  (the same _window_prefilter the windowed reads use) instead of
  a full-table scan on every cycles-route poll. The executed SQL
  is captured and asserted to carry the julianday prefilter, and
  a journal with many old rows still tallies the windows exactly.
  ``excluded`` now counts only the future-dated rows the bounded
  read sees: an old unparseable row is outside every served
  window and is not counted one by one (see the v2.5.153 test
  update for the same consequence).
"""
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import database as db

ROOT = Path(__file__).resolve().parents[1]
TMP = str(Path.home() / "workspace" / ".tmp-v25154" / "work")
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


class StreakRecencyTests(_DbCase):
    def test_stale_journal_reports_no_streak(self):
        # The audit's L1 probe: newest row 100 days old, a run
        # of 2 ready — the panel must no longer render it as a
        # "Current run".
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed(folder, [
                ("s-old2", "committed",
                 _stamp(NOW - timedelta(days=100))),
                ("s-old1", "committed",
                 _stamp(NOW - timedelta(days=100, hours=1))),
            ])
            trends = db.journal_trends(now=NOW)
            self.assertEqual(trends["streaks"],
                             {"ready": 0, "withheld": 0})
            self.assertIsNone(
                trends["streak_newest_age_seconds"])
            self.assertEqual(
                trends["windows"]["24h"]["current_total"], 0)

    def test_streak_capped_at_longest_window(self):
        # Five committed rows, newest first: 3 within 30d, 2 at
        # 40d. The run is capped at the 30d bound, not extended
        # by the older rows.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed(folder, [
                ("c-40b", "committed",
                 _stamp(NOW - timedelta(days=40))),
                ("c-40a", "committed",
                 _stamp(NOW - timedelta(days=40, hours=1))),
                ("c-3h", "committed",
                 _stamp(NOW - timedelta(hours=3))),
                ("c-2h", "committed",
                 _stamp(NOW - timedelta(hours=2))),
                ("c-1h", "committed",
                 _stamp(NOW - timedelta(hours=1))),
            ])
            trends = db.journal_trends(now=NOW)
            self.assertEqual(trends["streaks"],
                             {"ready": 3, "withheld": 0})
            self.assertEqual(
                trends["streak_newest_age_seconds"], 3600)
            # The 40d rows still count in the 30d prior window.
            self.assertEqual(
                trends["windows"]["30d"]["prior_total"], 2)

    def test_streak_age_is_newest_row_of_the_run(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed(folder, [
                ("a-base", "committed",
                 _stamp(NOW - timedelta(days=2))),
                ("a-s2", "staged", _stamp(NOW - timedelta(hours=26))),
                ("a-s1", "staged", _stamp(NOW - timedelta(hours=25))),
            ])
            trends = db.journal_trends(now=NOW)
            self.assertEqual(trends["streaks"],
                             {"ready": 0, "withheld": 2})
            self.assertEqual(
                trends["streak_newest_age_seconds"], 25 * 3600)


class BoundedReadTests(_DbCase):
    def test_trends_read_is_sql_prefiltered(self):
        # Capture the SQL the trends read executes: it must
        # carry the julianday prefilter, never an unfiltered
        # full-table SELECT over scan_cycles.
        seen = []
        real_connect = sqlite3.connect

        def traced_connect(*args, **kwargs):
            conn = real_connect(*args, **kwargs)
            conn.set_trace_callback(seen.append)
            return conn

        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed(folder, [
                ("b-old", "committed",
                 _stamp(NOW - timedelta(days=100))),
                ("b-new", "committed",
                 _stamp(NOW - timedelta(hours=1))),
            ])
            with patch.object(db.sqlite3, "connect",
                              traced_connect):
                trends = db.journal_trends(now=NOW)
            self.assertEqual(trends["streaks"],
                             {"ready": 1, "withheld": 0})
            trend_queries = [
                sql for sql in seen
                if "scan_cycles" in sql
                and "SELECT state,started_utc" in sql]
            self.assertEqual(len(trend_queries), 1)
            self.assertIn("julianday(started_utc)",
                          trend_queries[0])
            self.assertIn("BETWEEN", trend_queries[0])

    def test_old_rows_do_not_change_windows_or_excluded(self):
        # 300 old rows (100d, one future-dated, one unparseable)
        # plus a recent mix: the windows tally exactly, and
        # excluded counts only the in-window future row — the old
        # rows are outside every served window and are not
        # counted one by one.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            old = [("o-%03d" % i, "committed",
                    _stamp(NOW - timedelta(days=100)))
                   for i in range(300)]
            old.append(("o-future", "staged",
                        _stamp(NOW + timedelta(days=100))))
            old.append(("o-garbage", "committed", "zzz"))
            self._seed(folder, old + [
                ("n-rec", "recovered_incomplete",
                 _stamp(NOW - timedelta(hours=5))),
                ("n-c2", "committed",
                 _stamp(NOW - timedelta(hours=2))),
                ("n-c1", "committed",
                 _stamp(NOW - timedelta(hours=1))),
                ("n-future", "staged",
                 _stamp(NOW + timedelta(hours=1))),
            ])
            trends = db.journal_trends(now=NOW)
            self.assertEqual(
                trends["windows"]["24h"]["current_total"], 3)
            self.assertEqual(
                trends["windows"]["30d"]["current_total"], 3)
            self.assertEqual(trends["streaks"],
                             {"ready": 2, "withheld": 0})
            self.assertEqual(trends["excluded"], 1)
