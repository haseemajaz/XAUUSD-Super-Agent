"""v2.5.152 Bundle A — hardening + B-I3 (audit L1-L4, B-I3).

- L1: webhook history prune temp is per-process, so scanner+web
  prunes cannot interleave into one shared .tmp; a failed prune
  leaves no temp behind.
- L2: MT5 allowlist guard is recursive (patterns/ is production)
  with a getattr-shape scan — pinned in test_v25151_bundle_d.py
  (deliberate logged guard change), mutation-proven at
  implementation time with a planted patterns/evil.py.
- L3: history reader caps error length and read size (tail read,
  truncated flagged + counted); doctor truncates what it prints.
- L4: a crash-torn last line is terminated before the next
  append, so the new record is not concatenated onto it.
- B-I3: journal/digest windows are parse-correct and
  upper-bounded [since, now] with no future-skew tolerance —
  future-dated, offset-stamped and garbage rows no longer land
  in every window; the unwindowed journal list still shows them.
  A heartbeat more than a day ahead of the clock is garbage and
  reapable in both stores; the panel labels future heartbeats
  'future-dated' (Node test in journal_panel.test.cjs).
"""
import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import database as db
import doctor_cli
import trade_ledger
import webhook_alerts
from trade_ledger import TradeLedger

ROOT = Path(__file__).resolve().parents[1]
TMP = str(Path.home() / "workspace" / ".tmp-v25152" / "work")


def setUpModule():
    Path(TMP).mkdir(parents=True, exist_ok=True)


def _record(error=None, ts="2026-12-11T00:00:00+00:00"):
    return {"ts_utc": ts, "event": "cycle_recovered",
            "outcome": "failed", "host": "hooks.example.com",
            "process": "web", "error": error, "reason": None}


class HistoryHardeningTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=TMP)
        self.addCleanup(self._tmp.cleanup)
        self.data_dir = Path(self._tmp.name)
        self.history = self.data_dir / webhook_alerts.HISTORY_FILENAME

    def _write(self, *records):
        self.history.write_text(
            "".join(json.dumps(r) + "\n" for r in records),
            encoding="utf-8")

    # L1
    def test_prune_temp_is_per_process_and_cleaned_up(self):
        now = datetime.now(timezone.utc)
        with patch.object(webhook_alerts, "HISTORY_MAX_BYTES", 10):
            self.assertTrue(webhook_alerts.record_outcome(
                "cycle_recovered", "delivered", "hooks.example.com",
                path=self.history, now=now))
        leftovers = [p.name for p in self.data_dir.iterdir()
                     if p.name != webhook_alerts.HISTORY_FILENAME]
        self.assertEqual(leftovers, [])
        source = (ROOT / "webhook_alerts.py").read_text(
            encoding="utf-8")
        self.assertIn("os.getpid()", source)
        self.assertNotIn('path.name + ".tmp"', source)

    def test_failed_prune_leaves_no_temp_behind(self):
        now = datetime.now(timezone.utc)
        self._write(_record())
        with patch.object(webhook_alerts, "HISTORY_MAX_BYTES", 10), \
                patch.object(webhook_alerts.os, "replace",
                             side_effect=OSError("boom")):
            # record_outcome stays best-effort: False, never raises.
            self.assertFalse(webhook_alerts.record_outcome(
                "cycle_recovered", "delivered", "hooks.example.com",
                path=self.history, now=now))
        leftovers = [p.name for p in self.data_dir.iterdir()
                     if p.name != webhook_alerts.HISTORY_FILENAME]
        self.assertEqual(leftovers, [])

    # L4
    def test_torn_last_line_does_not_swallow_next_record(self):
        self.history.write_text('{"ts_utc": "2026-12-11T00:0',
                                encoding="utf-8")  # crash-torn, no \n
        self.assertTrue(webhook_alerts.record_outcome(
            "cycle_recovered", "delivered", "hooks.example.com",
            path=self.history))
        read = webhook_alerts.read_history(self.history)
        self.assertEqual(len(read["records"]), 1)
        self.assertEqual(read["records"][0]["outcome"], "delivered")
        self.assertEqual(read["corrupt"], 1)  # the torn fragment

    def test_append_to_newline_terminated_file_adds_no_blank(self):
        self._write(_record(error="URLError"))
        self.assertTrue(webhook_alerts.record_outcome(
            "cycle_recovered", "delivered", "hooks.example.com",
            path=self.history))
        read = webhook_alerts.read_history(self.history)
        self.assertEqual(len(read["records"]), 2)
        self.assertEqual(read["corrupt"], 0)

    # L3
    def test_overlength_planted_error_is_corrupt_never_echoed(self):
        planted = "SECRETTOKEN" + "A" * 100_000
        self._write(_record(error=planted),
                    _record(error="URLError"))
        read = webhook_alerts.read_history(self.history)
        self.assertEqual(len(read["records"]), 1)
        self.assertEqual(read["corrupt"], 1)
        line = doctor_cli.check_webhook_history(self.data_dir)
        self.assertNotIn("SECRETTOKEN", line["detail"])
        self.assertLess(len(line["detail"]), 1000)

    def test_error_at_cap_passes_one_over_fails(self):
        cap = webhook_alerts.HISTORY_ERROR_MAX_CHARS
        self._write(_record(error="E" * cap),
                    _record(error="E" * (cap + 1)))
        read = webhook_alerts.read_history(self.history)
        self.assertEqual(len(read["records"]), 1)
        self.assertEqual(read["corrupt"], 1)
        # The writer coerces an over-length error to None too.
        self.assertTrue(webhook_alerts.record_outcome(
            "cycle_recovered", "failed", "hooks.example.com",
            error="E" * (cap + 1), path=self.history))
        last = webhook_alerts.read_history(self.history)["records"][-1]
        self.assertIsNone(last["error"])

    def test_doctor_truncates_even_if_reader_is_bypassed(self):
        summary = {
            "exists": True, "total": 1,
            "by_outcome": {"delivered": 0, "failed": 1,
                           "skipped": 0, "suppressed": 0},
            "by_process": {"scanner": 0, "web": 1},
            "corrupt": 0, "truncated": False,
            "last": _record(error="SECRETTOKEN" + "A" * 5000),
        }
        with patch.object(webhook_alerts, "history_summary",
                          return_value=summary):
            line = doctor_cli.check_webhook_history(self.data_dir)
        self.assertNotIn("A" * 100, line["detail"])
        self.assertIn("…", line["detail"])

    def test_huge_planted_file_read_is_bounded_tail(self):
        good = json.dumps(_record(error="URLError")) + "\n"
        with self.history.open("w", encoding="utf-8") as handle:
            handle.write("x" * 5000 + "\n")  # planted head
            for _ in range(50):
                handle.write(good)
        with patch.object(webhook_alerts, "HISTORY_READ_MAX_BYTES",
                          2000):
            read = webhook_alerts.read_history(self.history)
            summary = webhook_alerts.history_summary(self.history)
        self.assertTrue(read["truncated"])
        self.assertTrue(summary["truncated"])
        # Newest tail records survive; skipped head counts corrupt.
        self.assertGreater(len(read["records"]), 0)
        self.assertLess(len(read["records"]), 50)
        self.assertGreaterEqual(read["corrupt"], 1)
        with patch.object(webhook_alerts, "HISTORY_READ_MAX_BYTES",
                          2000):
            line = doctor_cli.check_webhook_history(self.data_dir)
        self.assertEqual(line["status"], doctor_cli.WARN)
        self.assertIn("newest tail only", line["detail"])


class _DbCase(unittest.TestCase):
    def _db(self, folder):
        patchers = [patch.object(db, "DB_PATH",
                                 Path(folder) / "scanner.db"),
                    patch.object(db, "DATA_DIR", Path(folder))]
        for p in patchers:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in patchers])
        db.init_db()

    def _seed_cycles(self, folder, rows):
        conn = sqlite3.connect(str(Path(folder) / "scanner.db"))
        for cycle_id, state, started in rows:
            conn.execute(
                "INSERT INTO scan_cycles(cycle_id,state,scan_count,"
                "started_utc,owner,heartbeat_utc) VALUES (?,?,1,?,?,?)",
                (cycle_id, state, started, "other-process", started))
        conn.commit()
        conn.close()


class JournalWindowTests(_DbCase):
    def _rows(self):
        now = datetime.now(timezone.utc)
        fmt = lambda moment: moment.isoformat()  # noqa: E731
        return now, [
            ("c-in", "committed", fmt(now - timedelta(hours=1))),
            # Same instant as c-in written with a +05:00 offset:
            # lexicographically 'later', by instant identical.
            ("c-offset", "committed",
             (now - timedelta(hours=1)).astimezone(
                 timezone(timedelta(hours=5))).isoformat()),
            # Offset stamp whose string looks in-window but whose
            # instant is before the bound (now-25h at -05:00 reads
            # as now-20h lexicographically).
            ("c-offset-out", "committed",
             (now - timedelta(hours=25)).astimezone(
                 timezone(timedelta(hours=-5))).isoformat()),
            ("c-future", "staged", fmt(now + timedelta(days=1))),
            ("c-future-far", "committed",
             fmt(now + timedelta(days=3650))),
            ("c-garbage", "committed", "zzz"),
            ("c-garbage-date", "committed", "9999-99-99"),
            ("c-naive", "committed",
             (now - timedelta(hours=1)).replace(tzinfo=None).isoformat()),
            ("c-old", "committed", fmt(now - timedelta(days=40))),
        ]

    def test_window_is_parse_correct_and_upper_bounded(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            now, rows = self._rows()
            self._seed_cycles(folder, rows)
            since = (now - timedelta(hours=24)).isoformat()
            got = [r["cycle_id"]
                   for r in db.recent_cycles(50, since_utc=since)]
            self.assertEqual(sorted(got), ["c-in", "c-offset"])
            rows_out, total = db.recent_cycles_with_total(
                1, since_utc=since)
            self.assertEqual(total, 2)
            self.assertEqual(len(rows_out), 1)
            summary = db.cycle_summary_since(since)
            self.assertEqual(summary, {"committed": 2, "total": 2})

    def test_unwindowed_list_still_shows_future_and_garbage(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            _now, rows = self._rows()
            self._seed_cycles(folder, rows)
            got = {r["cycle_id"] for r in db.recent_cycles(50)}
            self.assertEqual(got, {r[0] for r in rows})
            _rows_out, total = db.recent_cycles_with_total(50)
            self.assertEqual(total, len(rows))

    def test_summary_bound_is_normalised(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            now, rows = self._rows()
            self._seed_cycles(folder, rows)
            # Offset bound naming the same instant as now-24h UTC.
            bound = (now - timedelta(hours=24)).astimezone(
                timezone(timedelta(hours=5))).isoformat()
            self.assertEqual(db.cycle_summary_since(bound)["total"], 2)
            # Legacy naive / date-only bounds read as UTC.
            self.assertEqual(
                db.cycle_summary_since("2000-01-01")["total"], 4)
            # A future bound windows nothing (upper bound is now).
            future = (now + timedelta(days=1)).isoformat()
            self.assertEqual(db.cycle_summary_since(future),
                             {"total": 0})
            with self.assertRaises(ValueError):
                db.cycle_summary_since("not-a-date")

    def test_setups_resolved_window(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            now = datetime.now(timezone.utc)
            conn = sqlite3.connect(str(Path(folder) / "scanner.db"))
            cols = [r[1] for r in conn.execute("PRAGMA table_info(setups)")]
            def insert(name, exit_ts, fired_at):
                row = {c: "" for c in cols}
                row.update({"fired_at": fired_at, "fired_ts": 1.0,
                            "name": name, "direction": "BUY",
                            "timeframe": "M15", "outcome": "win",
                            "exit_ts": exit_ts, "pnl_r": 1.0,
                            "grade": "A", "confidence": 80.0,
                            "entry": 2400.0, "stop_loss": 2395.0,
                            "take_profit": 2410.0, "rr": 2.0})
                keys = [c for c in cols if c != "id"]
                conn.execute(
                    f"INSERT INTO setups({','.join(keys)}) "
                    f"VALUES ({','.join('?' * len(keys))})",
                    [row[k] for k in keys])
            fmt = lambda m: m.isoformat()  # noqa: E731
            insert("in", fmt(now - timedelta(hours=2)),
                   fmt(now - timedelta(days=2)))
            insert("future", fmt(now + timedelta(days=1)),
                   fmt(now - timedelta(hours=2)))
            insert("garbage", "zzz", fmt(now - timedelta(hours=2)))
            insert("offset-out",
                   (now - timedelta(hours=25)).astimezone(
                       timezone(timedelta(hours=-5))).isoformat(),
                   fmt(now - timedelta(days=2)))
            insert("legacy-fired", "",
                   fmt(now - timedelta(hours=3)))
            conn.commit()
            conn.close()
            since = (now - timedelta(hours=24)).isoformat()
            got = [r["name"] for r in db.setups_resolved_since(since)]
            self.assertEqual(got, ["legacy-fired", "in"])
            with self.assertRaises(ValueError):
                db.setups_resolved_since("junk")


class FutureHeartbeatTests(_DbCase):
    def test_caps_mirrored_in_both_stores(self):
        self.assertEqual(db.FUTURE_HEARTBEAT_CAP_SECONDS, 86400.0)
        self.assertEqual(trade_ledger.FUTURE_HEARTBEAT_CAP_SECONDS,
                         db.FUTURE_HEARTBEAT_CAP_SECONDS)

    def test_database_future_heartbeat_reapable_only_past_cap(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            now = datetime.now(timezone.utc)
            fmt = lambda m: m.isoformat()  # noqa: E731
            self._seed_cycles(folder, [
                ("peer-skewed", "staged", fmt(now + timedelta(hours=1))),
                ("peer-future", "staged", fmt(now + timedelta(days=2))),
                ("peer-live", "staged", fmt(now)),
            ])
            self.assertEqual(db.recover_cycles(), 1)
            self.assertEqual(db.cycle_state("peer-future"),
                             "recovered_incomplete")
            # Merely skewed (within the cap) is still a live peer.
            self.assertEqual(db.cycle_state("peer-skewed"), "staged")
            self.assertEqual(db.cycle_state("peer-live"), "staged")

    def test_ledger_future_heartbeat_reapable_only_past_cap(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            ledger = TradeLedger(str(Path(folder) / "super_agent.db"))
            try:
                ledger.begin_cycle("peer-skewed", 1,
                                   owner="other-process")
                ledger.begin_cycle("peer-future", 1,
                                   owner="other-process")
                now = datetime.now(timezone.utc)
                conn = sqlite3.connect(
                    str(Path(folder) / "super_agent.db"))
                for cycle_id, stamp in (
                        ("peer-skewed", now + timedelta(hours=1)),
                        ("peer-future", now + timedelta(days=2))):
                    conn.execute(
                        "UPDATE scan_cycles SET heartbeat_utc=?,"
                        "started_utc=? WHERE cycle_id=?",
                        (stamp.isoformat(), stamp.isoformat(), cycle_id))
                conn.commit()
                conn.close()
                self.assertEqual(ledger.recover_cycles(), 1)
                self.assertEqual(ledger.cycle_state("peer-future"),
                                 "recovered_incomplete")
                self.assertEqual(ledger.cycle_state("peer-skewed"),
                                 "staged")
            finally:
                ledger.close()


class PanelWordingTests(unittest.TestCase):
    def test_panel_labels_future_heartbeat(self):
        js = (ROOT / "static" / "journal_panel.js").read_text(
            encoding="utf-8")
        self.assertIn("future-dated", js)
        self.assertNotIn("Math.max(0,(nowMs-t)/1000)", js)


if __name__ == "__main__":
    unittest.main()
