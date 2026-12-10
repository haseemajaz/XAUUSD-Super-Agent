"""v2.5.140 Bundle B — journal truthfulness (audit T3 + T4).

T3: cycle heartbeats are periodic (CycleHeartbeat timer wired into
both scan loops), not only per-phase; and a cycle that was reaped as
recovered_incomplete but whose owner later commits must end truthfully
labelled 'committed_after_recovery' — commit_cycle reports the outcome
in both journal stores (database.py and trade_ledger.py).

T4 (option b — narrow the wording, do not invent architecture): the
DOCS/snapshot_cli restore-guard wording now states the guard's exact
scope (runtime-lease holders; lease-less direct writers excluded).
"""
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import database as db
from cycle_heartbeat import CycleHeartbeat, start_cycle_heartbeat
from trade_ledger import TradeLedger

ROOT = Path(__file__).resolve().parents[1]
TMP = tempfile.mkdtemp(prefix="xauusd-v25140-")


def _backdate(folder, table_db, cycle_id, seconds):
    conn = sqlite3.connect(str(Path(folder) / table_db))
    from datetime import datetime, timezone
    stamp = datetime.fromtimestamp(time.time() - seconds, timezone.utc).isoformat()
    conn.execute("UPDATE scan_cycles SET heartbeat_utc=? WHERE cycle_id=?",
                 (stamp, cycle_id))
    conn.commit()
    conn.close()


class CommitTruthfulnessDatabaseTests(unittest.TestCase):
    def _db(self, folder):
        patchers = [patch.object(db, "DB_PATH", Path(folder) / "scanner.db"),
                    patch.object(db, "DATA_DIR", Path(folder))]
        for p in patchers:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in patchers])
        db.init_db()

    def test_reaped_cycle_commit_is_truthful(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            db.begin_cycle("slow", 1, owner="other-process")
            _backdate(folder, "scanner.db", "slow", 400)  # lease lapsed
            self.assertEqual(db.recover_cycles(), 1)
            self.assertEqual(db.cycle_state("slow"), "recovered_incomplete")
            # The owner was alive all along — one very long phase — and
            # now finishes. The journal must record both facts.
            self.assertEqual(db.commit_cycle("slow"), "committed_after_recovery")
            self.assertEqual(db.cycle_state("slow"), "committed_after_recovery")
            # Recovery must not re-annotate a finished cycle, and a
            # repeat commit reports already_committed without changes.
            self.assertEqual(db.recover_cycles(), 0)
            self.assertEqual(db.commit_cycle("slow"), "already_committed")
            self.assertEqual(db.cycle_state("slow"), "committed_after_recovery")

    def test_commit_return_vocabulary(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            db.begin_cycle("plain", 1)
            self.assertEqual(db.commit_cycle("plain"), "committed")
            self.assertEqual(db.commit_cycle("plain"), "already_committed")
            self.assertEqual(db.commit_cycle("never-existed"), "unknown")


class CommitTruthfulnessLedgerTests(unittest.TestCase):
    def test_reaped_cycle_commit_is_truthful(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            ledger = TradeLedger(str(Path(folder) / "super_agent.db"))
            try:
                ledger.begin_cycle("slow", 1, owner="other-process")
                _backdate(folder, "super_agent.db", "slow", 400)
                self.assertEqual(ledger.recover_cycles(), 1)
                self.assertEqual(ledger.cycle_state("slow"), "recovered_incomplete")
                self.assertEqual(ledger.commit_cycle("slow"),
                                 "committed_after_recovery")
                self.assertEqual(ledger.cycle_state("slow"),
                                 "committed_after_recovery")
                self.assertEqual(ledger.commit_cycle("slow"), "already_committed")
                self.assertEqual(ledger.commit_cycle("never-existed"), "unknown")
            finally:
                ledger.close()

    def test_normal_commit_reports_committed(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            ledger = TradeLedger(str(Path(folder) / "super_agent.db"))
            try:
                ledger.begin_cycle("plain", 1)
                self.assertEqual(ledger.commit_cycle("plain"), "committed")
            finally:
                ledger.close()


class PeriodicHeartbeatTests(unittest.TestCase):
    def test_timer_beats_repeatedly_and_survives_failures(self):
        beats = []

        def flaky(cid):
            beats.append(cid)
            if len(beats) == 1:
                raise RuntimeError("store hiccup")

        hb = CycleHeartbeat(flaky, "cyc", interval=0.05).start()
        try:
            time.sleep(0.32)
        finally:
            hb.stop()
        self.assertGreaterEqual(len(beats), 3)  # kept beating after the raise

    def test_start_helper_guards(self):
        self.assertIsNone(start_cycle_heartbeat(lambda cid: None, None))
        self.assertIsNone(start_cycle_heartbeat(lambda cid: None, ""))
        hb = start_cycle_heartbeat(lambda cid: None, "cyc", interval=0.05)
        self.assertIsNotNone(hb)
        hb.stop()

    def test_periodic_beat_keeps_long_cycle_unreaped_database(self):
        # A cycle in one very long phase: no phase beats at all, only
        # the timer. Past the 300 s lease it must still be 'staged'.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            patchers = [patch.object(db, "DB_PATH", Path(folder) / "scanner.db"),
                        patch.object(db, "DATA_DIR", Path(folder))]
            for p in patchers:
                p.start()
            try:
                db.init_db()
                db.begin_cycle("longphase", 1, owner="other-process")
                _backdate(folder, "scanner.db", "longphase", 400)
                hb = start_cycle_heartbeat(db.heartbeat_cycle, "longphase",
                                           interval=0.05)
                try:
                    time.sleep(0.25)  # timer refreshes the heartbeat
                finally:
                    hb.stop()
                self.assertEqual(db.recover_cycles(), 0)
                self.assertEqual(db.cycle_state("longphase"), "staged")
                self.assertEqual(db.commit_cycle("longphase"), "committed")
            finally:
                for p in patchers:
                    p.stop()

    def test_periodic_beat_keeps_long_cycle_unreaped_ledger(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            ledger = TradeLedger(str(Path(folder) / "super_agent.db"))
            try:
                ledger.begin_cycle("longphase", 1, owner="other-process")
                _backdate(folder, "super_agent.db", "longphase", 400)
                hb = start_cycle_heartbeat(ledger.heartbeat_cycle, "longphase",
                                           interval=0.05)
                try:
                    time.sleep(0.25)
                finally:
                    hb.stop()
                self.assertEqual(ledger.recover_cycles(), 0)
                self.assertEqual(ledger.commit_cycle("longphase"), "committed")
            finally:
                ledger.close()


class WiringAndWordingTests(unittest.TestCase):
    def test_both_loops_start_the_periodic_heartbeat(self):
        server = (ROOT / "server.py").read_text()
        scanner = (ROOT / "scanner.py").read_text()
        self.assertIn("start_cycle_heartbeat(heartbeat_cycle, cycle_id)", server)
        self.assertIn("start_cycle_heartbeat(self.ledger.heartbeat_cycle, cycle_id)",
                      scanner)
        self.assertIn("cycle_hb.stop()", server)
        self.assertIn("cycle_hb.stop()", scanner)

    def test_t4_wording_states_the_guards_scope(self):
        docs = (ROOT / "DOCS.html").read_text()
        self.assertIn("do not hold that lease", docs)
        cli = (ROOT / "snapshot_cli.py").read_text()
        self.assertIn("do NOT hold the lease", cli)
        self.assertIn("ledger_cli", cli)


if __name__ == "__main__":
    unittest.main()
