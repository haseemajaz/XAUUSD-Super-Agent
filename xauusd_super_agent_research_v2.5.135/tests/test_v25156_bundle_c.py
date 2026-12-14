"""v2.5.156 Bundle C — doctor trends split (audit §4 L1).

The doctor's journal-trends line printed per-window totals
("last 24 hours: N cycles (prior M)") while the digest printed
the same windows plus the per-window ready/withheld split
("N cycles (R ready, W withheld; prior M)"). The split already
exists in the shared journal_trends_from_rows() by-state bucket
— the doctor just didn't render it.

- check_journal_trends now renders the current-window split
  per window (the same _window_split logic as the digest;
  'other' states named when present, never echoed), keeping
  totals/prior/run/age/excluded wording unchanged and the
  WARN/PASS posture unchanged. A malformed by-state bucket
  renders the line unavailable, never a zero split — the same
  discipline as the digest's malformed-bucket section.
"""
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import database as db
import doctor_cli

ROOT = Path(__file__).resolve().parents[1]
TMP = str(Path.home() / "workspace" / ".tmp-v25156" / "c" / "work")
NOW = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)


def setUpModule():
    Path(TMP).mkdir(parents=True, exist_ok=True)


def _stamp(moment):
    return moment.astimezone(timezone.utc).isoformat()


class _DbCase(unittest.TestCase):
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


class DoctorTrendsSplitTests(_DbCase):
    def test_split_shown_per_window_with_mixed_states(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seed(folder, [
                ("c1", "committed",
                 _stamp(NOW - timedelta(hours=1))),
                ("c2", "committed_after_recovery",
                 _stamp(NOW - timedelta(hours=2))),
                ("c3", "staged",
                 _stamp(NOW - timedelta(hours=5))),
                ("x1", "planted-secret-state",
                 _stamp(NOW - timedelta(hours=6))),
                ("c4", "recovered_incomplete",
                 _stamp(NOW - timedelta(days=3))),
                ("c5", "committed",
                 _stamp(NOW - timedelta(days=10))),
            ])
            line = doctor_cli.check_journal_trends(folder, now=NOW)
            self.assertEqual(line["status"], doctor_cli.PASS)
            detail = line["detail"]
            self.assertIn("last 24 hours: 4 cycles (2 ready, "
                          "1 withheld, 1 in an unrecognised state; "
                          "prior 0)", detail)
            # The 10-day-old row sits in the 7d prior window
            # ([14d, 7d)), so the 7d prior is 1, not 0.
            self.assertIn("last 7 days: 5 cycles (2 ready, "
                          "2 withheld, 1 in an unrecognised state; "
                          "prior 1)", detail)
            self.assertIn("last 30 days: 6 cycles (3 ready, "
                          "2 withheld, 1 in an unrecognised state; "
                          "prior 0)", detail)
            # Totals/prior/run/excluded wording unchanged.
            self.assertIn("Current run: 2 ready in a row.", detail)
            self.assertNotIn("planted-secret-state", detail)

    def test_stale_run_still_warns_with_split(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seed(folder, [
                ("c1", "committed",
                 _stamp(NOW - timedelta(days=3))),
                ("c2", "committed",
                 _stamp(NOW - timedelta(days=3, hours=1))),
            ])
            line = doctor_cli.check_journal_trends(folder, now=NOW)
            self.assertEqual(line["status"], doctor_cli.WARN)
            self.assertIn("last 7 days: 2 cycles (2 ready, "
                          "0 withheld; prior 0)", line["detail"])
            self.assertIn("Latest run: 2 ready in a row "
                          "(newest cycle 3d ago).",
                          line["detail"])
            self.assertNotIn("Current run: 2 ready",
                             line["detail"])

    def test_malformed_bucket_is_unavailable(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seed(folder, [
                ("c1", "committed",
                 _stamp(NOW - timedelta(hours=1))),
            ])
            good = db.journal_trends_from_rows(
                [("committed", _stamp(NOW - timedelta(hours=1)))],
                NOW)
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
            with patch.object(db, "journal_trends_from_rows",
                              return_value=broken):
                line = doctor_cli.check_journal_trends(folder,
                                                       now=NOW)
            self.assertEqual(line["status"], doctor_cli.WARN)
            self.assertIn("journal trends unavailable",
                          line["detail"])
            self.assertNotIn("Current run", line["detail"])
            # A negative count in the bucket is malformed too.
            broken2 = dict(good)
            windows2 = {name: dict(window)
                        for name, window in good["windows"].items()}
            windows2["7d"] = dict(windows2["7d"])
            current2 = dict(windows2["7d"]["current"])
            current2["staged"] = -1
            windows2["7d"]["current"] = current2
            broken2["windows"] = windows2
            with patch.object(db, "journal_trends_from_rows",
                              return_value=broken2):
                line = doctor_cli.check_journal_trends(folder,
                                                       now=NOW)
            self.assertEqual(line["status"], doctor_cli.WARN)
            self.assertIn("journal trends unavailable",
                          line["detail"])


if __name__ == "__main__":
    unittest.main()
