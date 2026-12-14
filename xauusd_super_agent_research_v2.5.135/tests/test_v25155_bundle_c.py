"""v2.5.155 Bundle C — digest/doctor parity (audit §6 C).

- The doctor prints the trends/streak line: per-window totals
  and the ready/withheld run from the same journal_trends()
  aggregation the panel and the digest use, with the stale-run
  wording ("Latest run", WARN) and the excluded-row disclosure.
  The doctor is a one-shot CLI, so computing trends there pays
  no per-poll cost and leaves the server's on-demand/cached
  discipline (Bundle A) untouched; it reads through its own
  read-only --data-dir URI and stays read-only (no pruning
  unless its existing opt-in flag is given).
- The digest shows the ready/withheld split per window (the
  by-state split already exists in the aggregation; the digest
  showed window totals only). Wording follows Bundle A: a run
  with no age renders the section unavailable, never "Current
  run", and "excluded" keeps its "within the served windows"
  scope in the digest — the doctor's whole-journal read counts
  every such row, so its line carries no such qualifier.

Deliberate logged seam changes: the v2.5.152 doctor test now
expects 18 run_checks lines (17 -> 18, the new journal-trends
line); the v2.5.154 digest test now asserts the window split
wording ("3 cycles (2 ready, 1 withheld; prior 0)") instead of
the totals-only wording.
"""
import hashlib
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import database as db
import digest_cli
import doctor_cli

ROOT = Path(__file__).resolve().parents[1]
TMP = str(Path.home() / "workspace" / ".tmp-v25155" / "c" / "work")
NOW = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)


def setUpModule():
    Path(TMP).mkdir(parents=True, exist_ok=True)


def _stamp(moment):
    return moment.astimezone(timezone.utc).isoformat()


class _DbCase(unittest.TestCase):
    def _db(self, folder):
        patchers = [patch.object(db, "DB_PATH",
                                 Path(folder) / "scanner.db"),
                    patch.object(db, "DATA_DIR", Path(folder)),
                    patch.object(digest_cli, "DATA_DIR", Path(folder))]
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
        for cycle_id, state, started in rows:
            conn.execute(
                "INSERT INTO scan_cycles(cycle_id,state,scan_count,"
                "started_utc,owner,heartbeat_utc) "
                "VALUES (?,?,1,?,?,?)",
                (cycle_id, state, started, "test", started))
        conn.commit()
        conn.close()


class DigestWindowSplitTests(_DbCase):
    def _collect_render(self):
        summary = digest_cli.collect(timedelta(days=7), "7d")
        return summary, digest_cli.render_html(summary)

    def test_window_split_shows_ready_withheld_per_window(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            now = datetime.now(timezone.utc)
            self._seed(folder, [
                ("d-c1", "committed",
                 _stamp(now - timedelta(hours=1))),
                ("d-c2", "committed",
                 _stamp(now - timedelta(hours=2))),
                ("d-s1", "staged",
                 _stamp(now - timedelta(hours=5))),
                ("d-r1", "recovered_incomplete",
                 _stamp(now - timedelta(days=3))),
                ("d-c3", "committed",
                 _stamp(now - timedelta(days=10))),
            ])
            _, rendered = self._collect_render()
            self.assertIn("last 24 hours: 3 cycles (2 ready, "
                          "1 withheld; prior 0)", rendered)
            # The 10-day-old row sits in the 7d prior window
            # ([14d, 7d)), so the 7d prior is 1, not 0.
            self.assertIn("last 7 days: 4 cycles (2 ready, "
                          "2 withheld; prior 1)", rendered)
            self.assertIn("last 30 days: 5 cycles (3 ready, "
                          "2 withheld; prior 0)", rendered)
            self.assertIn("Current run: 2 ready in a row.", rendered)

    def test_window_split_stale_run_still_latest_run(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            now = datetime.now(timezone.utc)
            self._seed(folder, [
                ("d-old1", "committed",
                 _stamp(now - timedelta(days=3))),
                ("d-old2", "committed",
                 _stamp(now - timedelta(days=3, hours=1))),
            ])
            _, rendered = self._collect_render()
            self.assertIn("last 24 hours: 0 cycles (0 ready, "
                          "0 withheld; prior 0)", rendered)
            self.assertIn("Latest run: 2 ready in a row "
                          "(newest cycle 3d ago).", rendered)
            self.assertNotIn("Current run: 2 ready", rendered)

    def test_window_split_other_state_stated_never_echoed(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            now = datetime.now(timezone.utc)
            self._seed(folder, [
                ("d-x", "planted-secret-state",
                 _stamp(now - timedelta(hours=1))),
            ])
            _, rendered = self._collect_render()
            self.assertIn("last 24 hours: 1 cycles (0 ready, "
                          "0 withheld, 1 in an unrecognised state; "
                          "prior 0)", rendered)
            self.assertNotIn("planted-secret-state", rendered)

    def test_window_split_malformed_is_unavailable(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            now = datetime.now(timezone.utc)
            self._seed(folder, [
                ("d-c1", "committed",
                 _stamp(now - timedelta(hours=1))),
            ])
            good = db.journal_trends()
            # A by-state bucket missing a named count is
            # malformed, never rendered as a zero split.
            broken = dict(good)
            windows = {name: dict(window)
                       for name, window in good["windows"].items()}
            windows["24h"] = dict(windows["24h"])
            current = dict(windows["24h"]["current"])
            del current["committed"]
            windows["24h"]["current"] = current
            broken["windows"] = windows
            with patch.object(db, "journal_trends",
                              return_value=broken):
                _, rendered = self._collect_render()
            self.assertIn("Journal trends unavailable in this "
                          "digest", rendered)
            # A negative count in the bucket is malformed too.
            broken2 = dict(good)
            windows2 = {name: dict(window)
                        for name, window in good["windows"].items()}
            windows2["7d"] = dict(windows2["7d"])
            current2 = dict(windows2["7d"]["current"])
            current2["staged"] = -1
            windows2["7d"]["current"] = current2
            broken2["windows"] = windows2
            with patch.object(db, "journal_trends",
                              return_value=broken2):
                _, rendered = self._collect_render()
            self.assertIn("Journal trends unavailable in this "
                          "digest", rendered)


class DoctorTrendsTests(_DbCase):
    def test_missing_database_passes_and_creates_nothing(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            line = doctor_cli.check_journal_trends(folder, now=NOW)
            self.assertEqual(line["status"], doctor_cli.PASS)
            self.assertEqual(line["check"], "journal-trends")
            self.assertIn("no scanner.db yet", line["detail"])
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_current_run_passes_with_totals_and_excluded(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seed(folder, [
                ("c1", "committed", _stamp(NOW - timedelta(hours=1))),
                ("c2", "committed", _stamp(NOW - timedelta(hours=2))),
                ("c3", "staged", _stamp(NOW - timedelta(hours=5))),
                ("c4", "recovered_incomplete",
                 _stamp(NOW - timedelta(days=3))),
                ("c5", "committed", _stamp(NOW - timedelta(days=10))),
                ("c6", "staged", _stamp(NOW + timedelta(hours=1))),
            ])
            before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                      for p in Path(folder).iterdir()}
            line = doctor_cli.check_journal_trends(folder, now=NOW)
            self.assertEqual(line["status"], doctor_cli.PASS)
            detail = line["detail"]
            self.assertIn("last 24 hours: 3 cycles (2 ready, "
                          "1 withheld; prior 0)",
                          detail)
            # The 10-day-old row sits in the 7d prior window
            # ([14d, 7d)), so the 7d prior is 1, not 0.
            self.assertIn("last 7 days: 4 cycles (2 ready, "
                          "2 withheld; prior 1)", detail)
            self.assertIn("last 30 days: 5 cycles (3 ready, "
                          "2 withheld; prior 0)", detail)
            self.assertIn("Current run: 2 ready in a row.", detail)
            # The doctor reads the whole journal, so its excluded
            # count is the whole-journal count and carries no
            # "within the served windows" qualifier.
            self.assertIn("1 future-dated or unreadable row(s) "
                          "excluded from trends.", detail)
            self.assertNotIn("within the served windows", detail)
            # Read-only: the check leaves the file byte-identical
            # with no sidecars.
            after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                     for p in Path(folder).iterdir()}
            self.assertEqual(before, after)

    def test_stale_run_warns_as_latest_run(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seed(folder, [
                ("c1", "committed",
                 _stamp(NOW - timedelta(days=3))),
                ("c2", "committed",
                 _stamp(NOW - timedelta(days=3, hours=1))),
            ])
            line = doctor_cli.check_journal_trends(folder, now=NOW)
            self.assertEqual(line["status"], doctor_cli.WARN)
            self.assertIn("Latest run: 2 ready in a row "
                          "(newest cycle 3d ago).",
                          line["detail"])
            self.assertNotIn("Current run: 2 ready",
                             line["detail"])

    def test_no_run_passes(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seed(folder, [
                ("c1", "committed",
                 _stamp(NOW - timedelta(days=40))),
            ])
            line = doctor_cli.check_journal_trends(folder, now=NOW)
            self.assertEqual(line["status"], doctor_cli.PASS)
            self.assertIn("No current run.", line["detail"])
            # The 40-day-old row is outside every current window
            # but inside the 30d prior window ([60d, 30d)).
            self.assertIn("last 30 days: 0 cycles (0 ready, "
                          "0 withheld; prior 1)",
                          line["detail"])

    def test_excluded_counts_whole_journal_not_bounded_read(self):
        # A future row and an unparseable row far outside every
        # served window still count here: the doctor reads the
        # whole journal, unlike the panel's bounded read.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seed(folder, [
                ("c1", "committed", _stamp(NOW - timedelta(hours=1))),
                ("c2", "staged", _stamp(NOW + timedelta(days=100))),
                ("c3", "committed", "not-a-stamp"),
            ])
            line = doctor_cli.check_journal_trends(folder, now=NOW)
            self.assertEqual(line["status"], doctor_cli.PASS)
            self.assertIn("2 future-dated or unreadable row(s) "
                          "excluded from trends.", line["detail"])

    def test_run_with_missing_age_is_unavailable(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seed(folder, [
                ("c1", "committed", _stamp(NOW - timedelta(hours=1))),
            ])
            broken = {
                "windows": {
                    name: {"current_total": 1, "prior_total": 0,
                           "current": {"committed": 1,
                                       "committed_after_recovery": 0,
                                       "recovered_incomplete": 0,
                                       "staged": 0, "other": 0},
                           "prior": {"committed": 0,
                                     "committed_after_recovery": 0,
                                     "recovered_incomplete": 0,
                                     "staged": 0, "other": 0}}
                    for name in ("24h", "7d", "30d")},
                "streaks": {"ready": 1, "withheld": 0},
                "streak_newest_age_seconds": None,
                "excluded": 0,
                "generated_at": NOW.isoformat()}
            with patch.object(db, "journal_trends_from_rows",
                              return_value=broken):
                line = doctor_cli.check_journal_trends(folder,
                                                       now=NOW)
            self.assertEqual(line["status"], doctor_cli.WARN)
            self.assertIn("journal trends unavailable",
                          line["detail"])
            self.assertNotIn("Current run", line["detail"])

    def test_directory_and_corrupt_warn_never_crash_or_create(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            (Path(folder) / "scanner.db").write_bytes(
                b"not a database at all" * 10)
            line = doctor_cli.check_journal_trends(folder, now=NOW)
            self.assertEqual(line["status"], doctor_cli.WARN)
            self.assertIn("journal trends unavailable",
                          line["detail"])
            self.assertEqual(
                sorted(p.name for p in Path(folder).iterdir()),
                ["scanner.db"])
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            (Path(folder) / "scanner.db").mkdir()
            line = doctor_cli.check_journal_trends(folder, now=NOW)
            self.assertEqual(line["status"], doctor_cli.WARN)
            self.assertIn("is a directory", line["detail"])

    def test_run_checks_is_18_with_trends_line(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            lines = doctor_cli.run_checks(data_dir=folder, port=0)
            self.assertEqual(len(lines), 18)
            self.assertIn("journal-trends",
                          [entry["check"] for entry in lines])
            trends = [e for e in lines
                      if e["check"] == "journal-trends"][0]
            self.assertEqual(trends["status"], doctor_cli.PASS)
            self.assertIn("no scanner.db yet", trends["detail"])


class TrendsFromRowsTests(_DbCase):
    def test_from_rows_matches_journal_trends(self):
        # The shared aggregation: the same rows give the same
        # payload through the prefiltered journal_trends() and
        # through journal_trends_from_rows() directly.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed(folder, [
                ("c1", "committed", _stamp(NOW - timedelta(hours=1))),
                ("c2", "committed", _stamp(NOW - timedelta(hours=2))),
                ("c3", "staged", _stamp(NOW - timedelta(hours=5))),
                ("c4", "recovered_incomplete",
                 _stamp(NOW - timedelta(days=3))),
            ])
            via_route = db.journal_trends(now=NOW)
            conn = sqlite3.connect(str(Path(folder) / "scanner.db"))
            rows = conn.execute(
                "SELECT state,started_utc FROM scan_cycles").fetchall()
            conn.close()
            via_rows = db.journal_trends_from_rows(rows, now=NOW)
            self.assertEqual(via_rows, via_route)

    def test_from_rows_is_order_independent(self):
        # The doctor reads the whole table unordered; an
        # out-of-order insert must not invert the run.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            rows = [
                ("c1", "committed", _stamp(NOW - timedelta(hours=1))),
                ("c2", "recovered_incomplete",
                 _stamp(NOW - timedelta(hours=2))),
            ]
            payload = db.journal_trends_from_rows(
                [(state, started) for _, state, started in rows],
                now=NOW)
            self.assertEqual(payload["streaks"],
                             {"ready": 1, "withheld": 0})
            reversed_payload = db.journal_trends_from_rows(
                [(state, started)
                 for _, state, started in reversed(rows)],
                now=NOW)
            self.assertEqual(reversed_payload, payload)


if __name__ == "__main__":
    unittest.main()
