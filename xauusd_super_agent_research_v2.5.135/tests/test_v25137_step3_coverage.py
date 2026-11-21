"""v2.5.137 Step 3 — quote coverage + cycle recovery regressions.

Acceptance cases from the user review for coverage, plus crash-injection
tests for the cycle journal. Legacy rows must read coverage=unknown and
must never be retroactively declared reliable.
"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import database as db
from quote_coverage import assess_coverage

W0, W1 = 1_000_000.0, 1_003_600.0  # one-hour window


class CoverageAssessmentTests(unittest.TestCase):
    def test_no_samples_is_insufficient(self):
        r = assess_coverage([], W0, W1, outcome="expired")
        self.assertEqual(r["state"], "insufficient-or-unknown")
        self.assertEqual(r["sample_count"], 0)
        self.assertFalse(r["window_complete"])

    def test_uninterrupted_series_observed_crossing(self):
        samples = [W0 + 60 * i for i in range(31)]
        r = assess_coverage(samples, W0, W0 + 1800, outcome="win", crossing_ts=samples[-1])
        self.assertEqual(r["state"], "observed-crossing")
        self.assertTrue(r["window_complete"])

    def test_long_gap_before_crossing_is_insufficient(self):
        samples = [W0 + 10, W0 + 3000, W0 + 3060]
        r = assess_coverage(samples, W0, W1, outcome="win", crossing_ts=W0 + 3060)
        self.assertEqual(r["state"], "insufficient-or-unknown")
        self.assertGreaterEqual(r["interruptions"], 1)

    def test_gap_across_boundary_no_crossing_sample(self):
        samples = [W0 + 60 * i for i in range(10)]
        r = assess_coverage(samples, W0, W1, outcome="win", crossing_ts=W0 + 3000)
        self.assertEqual(r["state"], "insufficient-or-unknown")

    def test_market_closure_window_expiry_not_complete(self):
        samples = [W0 + 60 * i for i in range(10)] + [W1 - 600 + 60 * i for i in range(10)]
        r = assess_coverage(samples, W0, W1, outcome="expired")
        self.assertEqual(r["state"], "insufficient-or-unknown")
        self.assertFalse(r["window_complete"])

    def test_full_coverage_expiry(self):
        samples = [W0 + 120 * i for i in range(31)]
        r = assess_coverage(samples, W0, W1, outcome="expired")
        self.assertEqual(r["state"], "expiry")
        self.assertTrue(r["window_complete"])

    def test_out_of_order_and_duplicates_match_sorted(self):
        samples = [W0 + 120 * i for i in range(31)]
        messy = list(reversed(samples)) + samples[:5] + [samples[3]]
        a = assess_coverage(samples, W0, W1, outcome="expired")
        b = assess_coverage(messy, W0, W1, outcome="expired")
        self.assertEqual(a, b)

    def test_corrupted_timestamps_discarded_not_repaired(self):
        samples = [W0 + 120 * i for i in range(31)] + [float("nan"), -5, "junk", None]
        r = assess_coverage(samples, W0, W1, outcome="expired")
        self.assertEqual(r["state"], "expiry")
        self.assertEqual(r["corrupted_samples"], 4)
        self.assertEqual(r["sample_count"], 31)

    def test_error_outcome(self):
        r = assess_coverage([W0 + 60], W0, W1, outcome="error")
        self.assertEqual(r["state"], "error")

    def test_configurable_threshold(self):
        samples = [W0, W0 + 900]
        strict = assess_coverage(samples, W0, W0 + 900, outcome="expired")
        lax = assess_coverage(samples, W0, W0 + 900, outcome="expired",
                              config={"max_gap_seconds": 3600})
        self.assertEqual(strict["state"], "insufficient-or-unknown")
        self.assertEqual(lax["state"], "expiry")


class CoveragePersistenceTests(unittest.TestCase):
    def _db(self, folder):
        patchers = [patch.object(db, "DB_PATH", Path(folder) / "scanner.db"),
                    patch.object(db, "DATA_DIR", Path(folder))]
        for p in patchers:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in patchers])
        db.init_db()

    def test_schema_v6_and_legacy_unknown(self):
        with tempfile.TemporaryDirectory(dir="/home/hatch/workspace/.tmp-v25137") as folder:
            self._db(folder)
            # v2.5.138 (T3): schema bumped to v7 for the cycle-journal
            # owner/heartbeat columns; the v6-era assertions in this test
            # (legacy coverage reads unknown) are unchanged.
            self.assertEqual(db.SCHEMA_VERSION, 7)
            sid = db.save_setup({
                "name": "Legacy", "direction": "BUY", "timeframe": "M5",
                "entry": 100.0, "sl": 99.0, "tp": 102.0, "rr": 2.0,
                "confidence": 80, "grade": "B",
            })
            cov = db.get_coverage(sid)
            self.assertEqual(cov["state"], "unknown")
            self.assertEqual(cov["coverage_version"], 0)

    def test_record_and_read_coverage(self):
        with tempfile.TemporaryDirectory(dir="/home/hatch/workspace/.tmp-v25137") as folder:
            self._db(folder)
            sid = db.save_setup({
                "name": "Cov", "direction": "BUY", "timeframe": "M5",
                "entry": 100.0, "sl": 99.0, "tp": 102.0, "rr": 2.0,
                "confidence": 80, "grade": "B",
            })
            record = assess_coverage([W0 + 60 * i for i in range(31)], W0, W0 + 1800,
                                      outcome="expired")
            db.record_coverage(sid, record)
            cov = db.get_coverage(sid)
            self.assertEqual(cov["state"], "expiry")
            self.assertEqual(cov["sample_count"], 31)
            # Idempotent rewrite: same record again changes nothing but
            # the updated_utc stamp.
            db.record_coverage(sid, record)
            again = db.get_coverage(sid)
            self.assertEqual({k: v for k, v in again.items() if k != "updated_utc"},
                             {k: v for k, v in cov.items() if k != "updated_utc"})


class CycleRecoveryTests(unittest.TestCase):
    def _db(self, folder):
        patchers = [patch.object(db, "DB_PATH", Path(folder) / "scanner.db"),
                    patch.object(db, "DATA_DIR", Path(folder))]
        for p in patchers:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in patchers])
        db.init_db()

    def test_crash_between_stage_and_commit_recovers_idempotently(self):
        with tempfile.TemporaryDirectory(dir="/home/hatch/workspace/.tmp-v25137") as folder:
            self._db(folder)
            db.begin_cycle("cycle-1", 7)
            sid = db.save_setup({
                "name": "CrashWindow", "direction": "BUY", "timeframe": "M5",
                "entry": 100.0, "sl": 99.0, "tp": 102.0, "rr": 2.0,
                "confidence": 80, "grade": "B",
            })
            # Simulated crash: no commit. Recovery marks it, history intact.
            self.assertEqual(db.recover_cycles(), 1)
            self.assertEqual(db.cycle_state("cycle-1"), "recovered_incomplete")
            self.assertEqual(db.recover_cycles(), 0)  # idempotent
            rows = db.get_pending_setups()
            self.assertEqual([r["id"] for r in rows], [sid])

    def test_committed_cycle_untouched_by_recovery(self):
        with tempfile.TemporaryDirectory(dir="/home/hatch/workspace/.tmp-v25137") as folder:
            self._db(folder)
            db.begin_cycle("cycle-2", 8)
            db.commit_cycle("cycle-2")
            self.assertEqual(db.recover_cycles(), 0)
            self.assertEqual(db.cycle_state("cycle-2"), "committed")
            # Duplicate begin/commit are no-ops (duplicate publication safe).
            db.begin_cycle("cycle-2", 8)
            db.commit_cycle("cycle-2")
            self.assertEqual(db.cycle_state("cycle-2"), "committed")


if __name__ == "__main__":
    unittest.main()
