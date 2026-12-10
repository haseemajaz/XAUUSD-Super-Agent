"""v2.5.138 Bundle C — scale & recovery finish.

T2: analytics cache returns exactly the uncached computation and
invalidates on data change; pending resolution fetches the tick window
once for all pending setups. T3: cycle-journal ownership/lease in both
stores (database + scanner ledger) — a live peer's cycle is never
reaped, a dead peer's is. T4: tolerance-based crossing anchor. T9:
data-dir snapshot/restore drill and signal-log retention.
"""
import sqlite3
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import database as db
from data_snapshot import restore_data_dir, snapshot_data_dir
from ledger_identity import stamp_text
from quote_coverage import assess_coverage
from trade_ledger import TradeLedger

TMPROOT = tempfile.mkdtemp(prefix="xauusd-v25138-")


def _setup(name="Fix", side="BUY"):
    return {"name": name, "direction": side, "timeframe": "M5", "entry": 100.,
            "sl": 99. if side == "BUY" else 101., "tp": 102. if side == "BUY" else 98.,
            "rr": 2., "confidence": 80, "grade": "B"}


class _DbCase(unittest.TestCase):
    def _db(self, folder):
        patchers = [patch.object(db, "DB_PATH", Path(folder) / "scanner.db"),
                    patch.object(db, "DATA_DIR", Path(folder))]
        for p in patchers:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in patchers])
        db.init_db()


class AnalyticsCacheTests(_DbCase):
    def test_cache_matches_direct_computation_and_invalidates(self):
        with tempfile.TemporaryDirectory(dir=TMPROOT) as folder:
            self._db(folder)
            sid = db.save_setup(_setup())
            db.resolve_setup(sid, "win", 102., 2.)
            first = db.get_backtest_analytics()
            # Direct (uncached) computation over the same rows.
            with db._read_connection() as conn:
                profile = db._guard_profile(conn)
                history = db._export_state(conn)
                trades = [dict(r) for r in conn.execute(
                    "SELECT * FROM setups ORDER BY fired_ts ASC,id ASC").fetchall()]
            direct = db._analytics_from_trades(trades, profile)
            direct["research_state"] = history
            direct["coverage"] = db.coverage_summary(
                [t["id"] for t in trades if t["outcome"] in {"win", "loss"}])
            strip = lambda d: {k: v for k, v in d.items() if k != "generated"}
            self.assertEqual(strip(first), strip(direct))
            second = db.get_backtest_analytics()  # cache hit
            self.assertEqual(strip(second), strip(direct))
            # A data change invalidates: a new resolved setup moves total_r.
            sid2 = db.save_setup(_setup("Fix2"))
            db.resolve_setup(sid2, "loss", 99., -1.)
            third = db.get_backtest_analytics()
            self.assertEqual(third["total_trades"], 2)
            self.assertEqual(third["total_r"], 1.0)


class BatchedResolutionTests(_DbCase):
    def test_single_tick_fetch_for_many_pending(self):
        with tempfile.TemporaryDirectory(dir=TMPROOT) as folder:
            self._db(folder)
            now = time.time()
            fired = now - 100
            sids = []
            for i in range(3):
                sid = db.save_setup(_setup(f"B{i}"))
                sids.append(sid)
                conn = db.get_conn()
                try:
                    with conn:
                        conn.execute("UPDATE setups SET fired_ts=? WHERE id=?",
                                     (fired + i, sid))
                finally:
                    conn.close()
            conn = db.get_conn()
            try:
                with conn:
                    for j, ts in enumerate((fired + 10, fired + 20, fired + 30)):
                        conn.execute(
                            "INSERT INTO price_ticks(ts,price,bid,ask,received_ts,observed_utc,time_basis)"
                            " VALUES(?,?,?,?,?,?,?)",
                            (ts, 102.1, 102.0, 102.2, now,
                             stamp_text(datetime.fromtimestamp(ts, timezone.utc)),
                             "broker_observed"))
            finally:
                conn.close()
            calls = []
            real_fetch = db.get_ticks_since

            def counting(*a, **k):
                calls.append(1)
                return real_fetch(*a, **k)

            with patch.object(db, "get_ticks_since", counting), \
                 patch("database.time.time", return_value=now):
                db.resolve_pending_via_ticks()
            self.assertEqual(len(calls), 1)  # one union fetch, not one per setup
            for sid in sids:
                row = [r for r in db.get_pending_setups() if r["id"] == sid]
                self.assertEqual(row, [])  # all resolved (win at TP)


class CycleLeaseDatabaseTests(_DbCase):
    def _backdate(self, folder, cycle_id, seconds):
        conn = sqlite3.connect(str(Path(folder) / "scanner.db"))
        stamp = datetime.fromtimestamp(time.time() - seconds, timezone.utc).isoformat()
        conn.execute("UPDATE scan_cycles SET heartbeat_utc=? WHERE cycle_id=?",
                     (stamp, cycle_id))
        conn.commit()
        conn.close()

    def test_live_peer_untouched_dead_peer_reaped(self):
        with tempfile.TemporaryDirectory(dir=TMPROOT) as folder:
            self._db(folder)
            db.begin_cycle("peer-live", 1, owner="other-process")
            db.begin_cycle("peer-dead", 1, owner="other-process")
            self._backdate(folder, "peer-dead", 3600)
            self.assertEqual(db.recover_cycles(), 1)
            self.assertEqual(db.cycle_state("peer-live"), "staged")
            self.assertEqual(db.cycle_state("peer-dead"), "recovered_incomplete")

    def test_own_cycle_reaped_immediately(self):
        with tempfile.TemporaryDirectory(dir=TMPROOT) as folder:
            self._db(folder)
            db.begin_cycle("mine", 1)
            self.assertEqual(db.recover_cycles(), 1)
            self.assertEqual(db.cycle_state("mine"), "recovered_incomplete")


class CycleLeaseLedgerTests(unittest.TestCase):
    def test_ledger_journal_two_process_semantics(self):
        with tempfile.TemporaryDirectory(dir=TMPROOT) as folder:
            ledger = TradeLedger(str(Path(folder) / "super_agent.db"))
            try:
                ledger.begin_cycle("peer-live", 1, owner="other-process")
                ledger.begin_cycle("peer-dead", 1, owner="other-process")
                conn = sqlite3.connect(str(Path(folder) / "super_agent.db"))
                stamp = datetime.fromtimestamp(time.time() - 3600, timezone.utc).isoformat()
                conn.execute("UPDATE scan_cycles SET heartbeat_utc=? WHERE cycle_id=?",
                             (stamp, "peer-dead"))
                conn.commit()
                conn.close()
                self.assertEqual(ledger.recover_cycles(), 1)
                self.assertEqual(ledger.cycle_state("peer-live"), "staged")
                self.assertEqual(ledger.cycle_state("peer-dead"), "recovered_incomplete")
                # Scanner crash path: own staged cycle, no commit.
                ledger.begin_cycle("crashed", 2)
                self.assertEqual(ledger.recover_cycles(), 1)
                self.assertEqual(ledger.cycle_state("crashed"), "recovered_incomplete")
                # Committed cycles are never reaped.
                ledger.begin_cycle("done", 3)
                ledger.commit_cycle("done")
                self.assertEqual(ledger.recover_cycles(), 0)
                self.assertEqual(ledger.cycle_state("done"), "committed")
            finally:
                ledger.close()


class CoverageToleranceTests(unittest.TestCase):
    W0 = 1_700_000_000.0

    def test_derived_crossing_inside_continuous_bracket_is_observed(self):
        samples = [self.W0 + 60 * i for i in range(31)]
        r = assess_coverage(samples, self.W0, self.W0 + 1800, outcome="win",
                            crossing_ts=self.W0 + 630)  # between samples, gap 60s
        self.assertEqual(r["state"], "observed-crossing")

    def test_crossing_inside_a_gap_is_not_observed(self):
        samples = [self.W0, self.W0 + 60, self.W0 + 3600]
        r = assess_coverage(samples, self.W0, self.W0 + 3600, outcome="win",
                            crossing_ts=self.W0 + 1800)
        self.assertEqual(r["state"], "insufficient-or-unknown")

    def test_crossing_within_epsilon_of_sample_is_observed(self):
        samples = [self.W0 + 60 * i for i in range(31)]
        r = assess_coverage(samples, self.W0, self.W0 + 1800, outcome="loss",
                            crossing_ts=self.W0 + 600 + 5e-7)
        self.assertEqual(r["state"], "observed-crossing")


class SnapshotRestoreTests(_DbCase):
    def test_snapshot_restore_drill(self):
        with tempfile.TemporaryDirectory(dir=TMPROOT) as folder, \
             tempfile.TemporaryDirectory(dir=TMPROOT) as snap:
            self._db(folder)
            sid = db.save_setup(_setup())
            db.resolve_setup(sid, "win", 102., 2.)
            manifest = snapshot_data_dir(snap, data_dir=Path(folder))
            self.assertIn("scanner.db", manifest["files"])
            db.save_setup(_setup("Later"))  # post-snapshot change
            self.assertEqual(len(db.get_pending_setups()), 1)
            outcome = restore_data_dir(snap, data_dir=Path(folder))
            self.assertEqual(outcome["restored"], ["scanner.db"])
            self.assertTrue(Path(outcome["preserved_current_db"]).exists())
            self.assertEqual(db.get_pending_setups(), [])  # back to snapshot state

    def test_corrupt_snapshot_is_refused(self):
        with tempfile.TemporaryDirectory(dir=TMPROOT) as folder, \
             tempfile.TemporaryDirectory(dir=TMPROOT) as snap:
            self._db(folder)
            db.save_setup(_setup())
            snapshot_data_dir(snap, data_dir=Path(folder))
            (Path(snap) / "scanner.db").write_bytes(b"corrupted")
            with self.assertRaises(ValueError):
                restore_data_dir(snap, data_dir=Path(folder))


class LogRetentionTests(unittest.TestCase):
    def test_prune_removes_only_old_signal_logs(self):
        import alerts
        with tempfile.TemporaryDirectory(dir=TMPROOT) as folder:
            old = Path(folder) / "signals_20200101.log"
            new = Path(folder) / f"signals_{datetime.now().strftime('%Y%m%d')}.log"
            other = Path(folder) / "signals_notes.log"
            for p in (old, new, other):
                p.write_text("x")
            removed = alerts.prune_signal_logs(90, log_dir=folder)
            self.assertEqual(removed, 1)
            self.assertFalse(old.exists())
            self.assertTrue(new.exists())
            self.assertTrue(other.exists())


if __name__ == "__main__":
    unittest.main()
