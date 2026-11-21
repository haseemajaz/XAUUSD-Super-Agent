"""v2.5.139 Bundle B — make the cache real.

T2: the analytics cache key is scoped to the computation's actual
inputs (setups + setup_coverage + profile + history identity).
Tick and signal writes — which analytics never reads — must NOT
invalidate; outcome and coverage writes MUST. T3: heartbeat_cycle()
is wired into both scan loops, so the 300 s journal lease is a real
lease: a long cycle that keeps heartbeating is never reaped and its
commit succeeds.
"""
import sqlite3
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import database as db
from trade_ledger import TradeLedger

ROOT = Path(__file__).resolve().parents[1]
TMP = Path("/home/hatch/workspace/.tmp-v25139")
TMP.mkdir(parents=True, exist_ok=True)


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

    def _counting_recomputes(self):
        counter = {"n": 0}
        real = db._analytics_from_trades

        def counting(*a, **k):
            counter["n"] += 1
            return real(*a, **k)

        p = patch.object(db, "_analytics_from_trades", counting)
        p.start()
        self.addCleanup(p.stop)
        return counter


class ScopedInvalidationTests(_DbCase):
    def test_tick_and_signal_writes_keep_cache_outcome_write_invalidates(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            sid = db.save_setup(_setup())
            db.resolve_setup(sid, "win", 102., 2.)
            counter = self._counting_recomputes()
            first = db.get_backtest_analytics()
            self.assertEqual(counter["n"], 1)
            # Tick write: not an analytics input.
            db.save_tick(2650.0, 2649.9, 2650.1)
            second = db.get_backtest_analytics()
            self.assertEqual(counter["n"], 1, "tick write must not invalidate")
            # Signal write: not an analytics input either.
            db.save_all_signal({"name": "Other", "direction": "BULLISH",
                                "signal": "BUY", "timeframe": "M5", "entry": 100.,
                                "sl": 99., "tp": 102., "rr": 2., "confidence": 80})
            third = db.get_backtest_analytics()
            self.assertEqual(counter["n"], 1, "signal write must not invalidate")
            strip = lambda d: {k: v for k, v in d.items()
                               if k not in ("generated", "research_state")}
            self.assertEqual(strip(first), strip(second))
            self.assertEqual(strip(first), strip(third))
            # Outcome write: an analytics input — must invalidate.
            sid2 = db.save_setup(_setup("Fix2"))
            db.resolve_setup(sid2, "loss", 99., -1.)
            fourth = db.get_backtest_analytics()
            self.assertEqual(counter["n"], 2, "outcome write must invalidate")
            self.assertEqual(fourth["total_trades"], 2)
            self.assertEqual(fourth["total_r"], 1.0)
            # Coverage write: also an analytics input.
            db.record_coverage(sid, {"state": "observed-crossing",
                                     "first_quote_utc": "2026-11-18T10:00:00+00:00",
                                     "last_quote_utc": "2026-11-18T10:30:00+00:00",
                                     "sample_count": 10, "max_gap_seconds": 30.0,
                                     "window_complete": True,
                                     "threshold_seconds": 300.0})
            fifth = db.get_backtest_analytics()
            self.assertEqual(counter["n"], 3, "coverage write must invalidate")
            self.assertEqual(fifth["coverage"]["observed-crossing"], 1)


class LongCycleLeaseTests(_DbCase):
    def _backdate(self, folder, table_db, cycle_id, seconds):
        conn = sqlite3.connect(str(Path(folder) / table_db))
        stamp = datetime.fromtimestamp(time.time() - seconds, timezone.utc).isoformat()
        conn.execute("UPDATE scan_cycles SET heartbeat_utc=? WHERE cycle_id=?",
                     (stamp, cycle_id))
        conn.commit()
        conn.close()

    def test_heartbeating_long_cycle_is_not_reaped_and_commits(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            db.begin_cycle("long", 1, owner="other-process")
            self._backdate(folder, "scanner.db", "long", 400)  # past the lease
            db.heartbeat_cycle("long")  # owner refreshes its lease
            self.assertEqual(db.recover_cycles(), 0)
            self.assertEqual(db.cycle_state("long"), "staged")
            db.commit_cycle("long")
            self.assertEqual(db.cycle_state("long"), "committed")

    def test_ledger_heartbeating_long_cycle_is_not_reaped(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            ledger = TradeLedger(str(Path(folder) / "super_agent.db"))
            try:
                ledger.begin_cycle("long", 1, owner="other-process")
                self._backdate(folder, "super_agent.db", "long", 400)
                ledger.heartbeat_cycle("long")
                self.assertEqual(ledger.recover_cycles(), 0)
                ledger.commit_cycle("long")
                self.assertEqual(ledger.cycle_state("long"), "committed")
            finally:
                ledger.close()


class HeartbeatWiringTests(unittest.TestCase):
    def test_both_loops_heartbeat_their_cycle(self):
        server = (ROOT / "server.py").read_text()
        scanner = (ROOT / "scanner.py").read_text()
        self.assertIn("heartbeat_cycle, recover_cycles", server)
        self.assertIn("heartbeat_cycle(cycle_id)", server)
        self.assertGreaterEqual(scanner.count("self.ledger.heartbeat_cycle(cycle_id)"), 2)


if __name__ == "__main__":
    unittest.main()
