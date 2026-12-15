"""v2.5.157 Bundle A — trends parity (audit §3 L1/L3).

L1: the panel trend line rendered only per-window totals
("last 24 hours: N cycles (prior M)") while the digest and
(since v2.5.156) the doctor render the per-window ready/withheld
split from the same by-state bucket. The panel now renders the
same split ("N cycles (R ready, W withheld; prior M)", with
"O in an unrecognised state" when the bucket has one) — a
malformed bucket renders no line, as before.

L3: a foreign newest row ended the streak with no disclosure —
the aggregation returned streaks 0/0, age null, excluded 0, and
the panel/digest/doctor all said "No current run." with no hint
that an unrecognised row broke the run.
journal_trends_from_rows() now reports
``streak_broken_by_unknown`` — True only when the newest row
the streak walk sees is in an unrecognised state (never folded
into ``excluded``, which is defined as future/unparseable rows)
— and all three surfaces disclose it instead of a bare
"No current run.". The row itself is never echoed: it is named
only as "an unrecognised state".
"""
import json
import sqlite3
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import database as db
import digest_cli
import doctor_cli

ROOT = Path(__file__).resolve().parents[1]
TMP = str(Path.home() / "workspace" / ".tmp-v25157" / "a" / "work")
NOW = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)


def setUpModule():
    Path(TMP).mkdir(parents=True, exist_ok=True)


def _stamp(moment):
    return moment.astimezone(timezone.utc).isoformat()


def _rows(*specs):
    # (state, hours-ago) pairs, newest last in the list.
    return [(state, _stamp(NOW - timedelta(hours=hours)))
            for state, hours in specs]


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
        for i, (state, started) in enumerate(rows):
            conn.execute(
                "INSERT INTO scan_cycles(cycle_id,state,scan_count,"
                "started_utc,owner,heartbeat_utc) "
                "VALUES (?,?,1,?,?,?)",
                (f"c{i}", state, started, "test", started))
        conn.commit()
        conn.close()


class StreakBrokenByUnknownTests(_DbCase):
    def test_foreign_newest_over_a_run_sets_flag(self):
        trends = db.journal_trends_from_rows(
            _rows(("committed", 3), ("committed", 2),
                  ("planted-secret-state", 1)), NOW)
        self.assertTrue(trends["streak_broken_by_unknown"])
        self.assertEqual(trends["streaks"], {"ready": 0,
                                             "withheld": 0})
        self.assertIsNone(trends["streak_newest_age_seconds"])
        # The flag is not folded into excluded, and the foreign
        # row is still counted under "other" in the windows.
        self.assertEqual(trends["excluded"], 0)
        self.assertEqual(trends["windows"]["24h"]["current"]
                         ["other"], 1)

    def test_foreign_newest_with_no_run_underneath_sets_flag(self):
        trends = db.journal_trends_from_rows(
            _rows(("planted-secret-state", 1)), NOW)
        self.assertTrue(trends["streak_broken_by_unknown"])
        self.assertEqual(trends["streaks"], {"ready": 0,
                                             "withheld": 0})

    def test_foreign_row_under_a_run_does_not_set_flag(self):
        trends = db.journal_trends_from_rows(
            _rows(("planted-secret-state", 3), ("committed", 2),
                  ("committed", 1)), NOW)
        self.assertFalse(trends["streak_broken_by_unknown"])
        self.assertEqual(trends["streaks"], {"ready": 2,
                                             "withheld": 0})

    def test_normal_run_does_not_set_flag(self):
        trends = db.journal_trends_from_rows(
            _rows(("committed", 2), ("committed", 1)), NOW)
        self.assertFalse(trends["streak_broken_by_unknown"])
        self.assertEqual(trends["streaks"], {"ready": 2,
                                             "withheld": 0})

    def test_foreign_newest_beyond_the_cutoff_does_not_set_flag(self):
        # A 40-day-old foreign row ends the walk at the cutoff,
        # not at the unknown state: the run is stale, not broken.
        trends = db.journal_trends_from_rows(
            _rows(("committed", 24 * 41),
                  ("planted-secret-state", 24 * 40)), NOW)
        self.assertFalse(trends["streak_broken_by_unknown"])
        self.assertEqual(trends["streaks"], {"ready": 0,
                                             "withheld": 0})

    def test_future_newest_is_skipped_then_foreign_sets_flag(self):
        trends = db.journal_trends_from_rows(
            _rows(("committed", 2),
                  ("planted-secret-state", 1),
                  ("staged", -1)), NOW)
        self.assertEqual(trends["excluded"], 1)
        self.assertTrue(trends["streak_broken_by_unknown"])

    def test_empty_journal_does_not_set_flag(self):
        trends = db.journal_trends_from_rows([], NOW)
        self.assertFalse(trends["streak_broken_by_unknown"])
        self.assertEqual(trends["streaks"], {"ready": 0,
                                             "withheld": 0})

    def test_flag_flows_through_the_db_read(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed(folder, _rows(
                ("committed", 3), ("committed", 2),
                ("planted-secret-state", 1)))
            trends = db.journal_trends(now=NOW)
            self.assertTrue(trends["streak_broken_by_unknown"])
            self.assertEqual(trends["streaks"],
                             {"ready": 0, "withheld": 0})


def _bucket(committed=0, after_recovery=0, incomplete=0,
            staged=0, other=0):
    return {"committed": committed,
            "committed_after_recovery": after_recovery,
            "recovered_incomplete": incomplete,
            "staged": staged, "other": other}


def _panel_windows():
    def _window(cur_total, pri_total, current):
        total = sum(current.values())
        assert total == cur_total, (total, cur_total)
        return {"current_total": cur_total,
                "prior_total": pri_total, "current": current,
                "prior": _bucket()}
    return {
        "24h": _window(5, 2, _bucket(committed=2,
                                     after_recovery=1,
                                     incomplete=1, staged=1)),
        "7d": _window(6, 1, _bucket(committed=2, incomplete=1,
                                    staged=2, other=1)),
        "30d": _window(6, 0, _bucket(committed=2,
                                     after_recovery=1,
                                     incomplete=1, staged=1,
                                     other=1)),
    }


def _panel_payload(**overrides):
    payload = {"windows": _panel_windows(),
               "streaks": {"ready": 2, "withheld": 0},
               "streak_newest_age_seconds": 3600,
               "streak_broken_by_unknown": False,
               "excluded": 0,
               "generated_at": NOW.isoformat()}
    payload.update(overrides)
    return payload


class PanelTrendLineTests(unittest.TestCase):
    def _render(self, payload):
        code = ("const panel=require(%s);"
                "console.log(JSON.stringify("
                "panel.trendLine(%s)));" % (
                    json.dumps(str(ROOT / "static"
                                   / "journal_panel.js")),
                    json.dumps(payload)))
        result = subprocess.run(["node", "-e", code],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_split_rendered_per_window(self):
        line = self._render(_panel_payload())
        self.assertIn("last 24 hours: 5 cycles (3 ready, "
                      "2 withheld; prior 2)", line)
        self.assertIn("last 7 days: 6 cycles (2 ready, "
                      "3 withheld, 1 in an unrecognised state; "
                      "prior 1)", line)
        self.assertIn("last 30 days: 6 cycles (3 ready, "
                      "2 withheld, 1 in an unrecognised state; "
                      "prior 0)", line)
        self.assertIn("Current run: 2 ready in a row.", line)

    def test_broken_run_discloses_instead_of_bare_no_run(self):
        payload = _panel_payload(
            streaks={"ready": 0, "withheld": 0},
            streak_newest_age_seconds=None,
            streak_broken_by_unknown=True)
        line = self._render(payload)
        self.assertIn("No current run — the newest cycle is in "
                      "an unrecognised state.", line)
        self.assertNotIn("No current run.</p>", line)
        # The bare wording is gone, not just extended.
        self.assertTrue(line.rstrip().endswith(
            "in an unrecognised state."))

    def test_unbroken_no_run_keeps_bare_wording(self):
        payload = _panel_payload(
            streaks={"ready": 0, "withheld": 0},
            streak_newest_age_seconds=None,
            streak_broken_by_unknown=False)
        line = self._render(payload)
        self.assertIn("No current run.", line)
        self.assertNotIn("unrecognised state.", line)

    def test_older_payload_without_flag_keeps_bare_wording(self):
        payload = _panel_payload(
            streaks={"ready": 0, "withheld": 0},
            streak_newest_age_seconds=None)
        del payload["streak_broken_by_unknown"]
        line = self._render(payload)
        self.assertIn("No current run.", line)

    def test_malformed_bucket_renders_no_line(self):
        payload = _panel_payload()
        del payload["windows"]["24h"]["current"]["committed"]
        self.assertEqual(self._render(payload), "")
        payload = _panel_payload()
        payload["windows"]["7d"]["current"]["staged"] = -1
        self.assertEqual(self._render(payload), "")

    def test_non_boolean_flag_renders_no_line(self):
        payload = _panel_payload(streak_broken_by_unknown="yes")
        self.assertEqual(self._render(payload), "")


def _digest_windows(current=1, prior=0):
    def _window(cur, pri):
        return {"current_total": cur, "prior_total": pri,
                "current": _bucket(committed=cur),
                "prior": _bucket(committed=pri)}
    return {"24h": _window(current, prior),
            "7d": _window(current, prior),
            "30d": _window(current, prior)}


class DigestBrokenRunTests(unittest.TestCase):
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

    def test_broken_run_discloses(self):
        payload = {"windows": _digest_windows(3, 0),
                   "streaks": {"ready": 0, "withheld": 0},
                   "streak_newest_age_seconds": None,
                   "streak_broken_by_unknown": True,
                   "excluded": 0,
                   "generated_at": NOW.isoformat()}
        rendered = self._render_with_trends(payload)
        self.assertIn("No current run — the newest cycle is in "
                      "an unrecognised state.", rendered)
        self.assertNotIn("No current run.</p>", rendered)

    def test_unbroken_no_run_keeps_bare_wording(self):
        payload = {"windows": _digest_windows(3, 0),
                   "streaks": {"ready": 0, "withheld": 0},
                   "streak_newest_age_seconds": None,
                   "streak_broken_by_unknown": False,
                   "excluded": 0,
                   "generated_at": NOW.isoformat()}
        rendered = self._render_with_trends(payload)
        self.assertIn("No current run.", rendered)
        self.assertNotIn("unrecognised state.", rendered)

    def test_non_boolean_flag_is_unavailable(self):
        payload = {"windows": _digest_windows(3, 0),
                   "streaks": {"ready": 0, "withheld": 0},
                   "streak_newest_age_seconds": None,
                   "streak_broken_by_unknown": "yes",
                   "excluded": 0,
                   "generated_at": NOW.isoformat()}
        rendered = self._render_with_trends(payload)
        self.assertIn("Journal trends unavailable in this digest",
                      rendered)


class DoctorBrokenRunTests(_DbCase):
    def test_broken_run_discloses_and_names_nothing(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seed(folder, _rows(
                ("committed", 3), ("committed", 2),
                ("planted-secret-state", 1)))
            line = doctor_cli.check_journal_trends(folder, now=NOW)
            self.assertEqual(line["status"], doctor_cli.PASS)
            self.assertIn("No current run — the newest cycle is "
                          "in an unrecognised state.",
                          line["detail"])
            self.assertNotIn("planted-secret-state",
                             line["detail"])
            # The split still renders alongside the disclosure.
            self.assertIn("last 24 hours: 3 cycles (2 ready, "
                          "0 withheld, 1 in an unrecognised state; "
                          "prior 0)", line["detail"])

    def test_unbroken_no_run_keeps_bare_wording(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            # Only a row older than the longest served window:
            # no run, and no foreign newest row to disclose.
            self._seed(folder, [("committed",
                                 _stamp(NOW - timedelta(days=40)))])
            line = doctor_cli.check_journal_trends(folder, now=NOW)
            self.assertEqual(line["status"], doctor_cli.PASS)
            self.assertIn("No current run.", line["detail"])
            self.assertNotIn("unrecognised state.",
                             line["detail"])


if __name__ == "__main__":
    unittest.main()
