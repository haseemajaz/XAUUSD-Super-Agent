"""v2.5.154 Bundle C — digest parity (audit §6 C, I1).

- The digest gains a trends/streak section from the same
  journal_trends() aggregation the panel renders, with the same
  excluded-row disclosure; a trends read that fails reports the
  section unavailable instead of dropping the digest. A stale run
  renders as "Latest run" with its age, as in the panel.
- The digest's by-event breakdown is zero-filled over the shared
  EVENT_VOCABULARY, as the doctor does — a zero for an event is an
  explicit zero, never an absence (audit I1).
"""
import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import database as db
import digest_cli
import webhook_alerts

ROOT = Path(__file__).resolve().parents[1]
TMP = str(Path.home() / "workspace" / ".tmp-v25154" / "work")


def setUpModule():
    Path(TMP).mkdir(parents=True, exist_ok=True)


def _stamp(moment):
    return moment.astimezone(timezone.utc).isoformat()


def _record(event="cycle_recovered", outcome="delivered",
            host="hooks.example.com", process="web", error=None,
            reason=None, ts=None):
    return {"ts_utc": (ts or datetime.now(timezone.utc)).isoformat(),
            "event": event, "outcome": outcome, "host": host,
            "process": process, "error": error, "reason": reason}


class DigestTrendsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=TMP)
        self.addCleanup(self._tmp.cleanup)
        self.folder = Path(self._tmp.name)
        self.data_dir = self.folder
        self.history = self.data_dir / webhook_alerts.HISTORY_FILENAME
        patchers = [patch.object(db, "DB_PATH",
                                 self.folder / "scanner.db"),
                    patch.object(db, "DATA_DIR", self.folder),
                    patch.object(digest_cli, "DATA_DIR", self.folder)]
        for patcher in patchers:
            patcher.start()
        self.addCleanup(lambda: [p.stop() for p in patchers])
        db.init_db()

    def _seed(self, rows):
        conn = sqlite3.connect(str(self.folder / "scanner.db"))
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

    def _collect_render(self):
        summary = digest_cli.collect(timedelta(days=7), "7d")
        return summary, digest_cli.render_html(summary)

    def test_digest_trends_match_panel_aggregation(self):
        now = datetime.now(timezone.utc)
        self._seed([
            ("d-staged", "staged", _stamp(now - timedelta(hours=5))),
            ("d-c2", "committed", _stamp(now - timedelta(hours=2))),
            ("d-c1", "committed", _stamp(now - timedelta(hours=1))),
            ("d-future", "staged", _stamp(now + timedelta(hours=1))),
        ])
        summary, rendered = self._collect_render()
        trends = summary["journal_trends"]
        self.assertEqual(trends["streaks"],
                         {"ready": 2, "withheld": 0})
        self.assertEqual(trends["windows"]["24h"]["current_total"],
                         3)
        self.assertIn("<h2>Journal trends and streaks</h2>",
                      rendered)
        # v2.5.155 Bundle C: each window now shows its
        # ready/withheld split, not just its total.
        self.assertIn("last 24 hours: 3 cycles (2 ready, "
                      "1 withheld; prior 0)",
                      rendered)
        self.assertIn("Current run: 2 ready in a row.", rendered)
        # v2.5.155 Bundle A (audit L2): the excluded wording now
        # names its bounded-read scope — rows outside the served
        # windows are not counted.
        self.assertIn("1 future-dated or unreadable row(s) "
                      "excluded from trends within the served "
                      "windows.", rendered)

    def test_digest_stale_run_is_latest_run(self):
        now = datetime.now(timezone.utc)
        self._seed([
            ("d-old2", "committed",
             _stamp(now - timedelta(days=3))),
            ("d-old1", "committed",
             _stamp(now - timedelta(days=3, hours=1))),
        ])
        _, rendered = self._collect_render()
        self.assertIn("Latest run: 2 ready in a row "
                      "(newest cycle 3d ago).", rendered)
        self.assertNotIn("Current run: 2 ready", rendered)

    def test_digest_trends_failure_is_unavailable_not_dropped(self):
        now = datetime.now(timezone.utc)
        self._seed([("d-c1", "committed",
                     _stamp(now - timedelta(hours=1)))])
        with patch.object(db, "journal_trends",
                          side_effect=RuntimeError("boom")):
            summary, rendered = self._collect_render()
        self.assertIsNone(summary["journal_trends"])
        self.assertIn("Journal trends unavailable in this digest",
                      rendered)

    def test_digest_by_event_zero_filled_like_doctor(self):
        now = datetime.now(timezone.utc)
        self.history.write_text(
            json.dumps(_record(ts=now), sort_keys=True) + "\n",
            encoding="utf-8")
        _, rendered = self._collect_render()
        self.assertIn("by event: setup_admitted 0, "
                      "cycle_withheld 0, cycle_recovered 1, "
                      "webhook_test 0, webhook 0", rendered)


if __name__ == "__main__":
    unittest.main()
