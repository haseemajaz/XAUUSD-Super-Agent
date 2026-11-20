import json
import math
import tempfile
import unittest
from pathlib import Path

from app_paths import atomic_write_json
from audit_log import AuditLogger
from candle_logic import candle_features
from demo_report import build_report
from drift_monitor import DriftMonitor
from trade_ledger import TradeLedger, utc_now


class V258EvidenceIntegrityTests(unittest.TestCase):
    def test_candle_features_reject_nonfinite_and_invalid_geometry(self):
        with self.assertRaises(ValueError):
            candle_features(
                {"Open": 100, "High": 101, "Low": 99, "Close": math.nan}
            )
        with self.assertRaisesRegex(ValueError, "geometry"):
            candle_features(
                {"Open": 100, "High": 98, "Low": 99, "Close": 100}
            )

    def test_atomic_json_rejects_nonstandard_nan_without_partial_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "strict.json"
            with self.assertRaises(ValueError):
                atomic_write_json(path, {"value": math.nan})
            self.assertFalse(path.exists())
            self.assertEqual(list(Path(folder).glob("*.tmp")), [])

    def test_drift_monitor_uses_only_resolved_win_loss_statuses(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger = TradeLedger(Path(folder) / "ledger.db")
            try:
                with ledger.db:
                    for index, (status, pnl) in enumerate(
                        [("WIN", 2.0), ("LOSS", -1.0)]
                        + [("EXPIRED", -10.0)] * 20
                        + [("ERROR", 0.0)] * 5
                    ):
                        signal_id = f"s{index}"
                        ledger.db.execute(
                            """INSERT INTO signals
                            (signal_id,created_utc,pattern) VALUES (?,?,?)""",
                            (signal_id, utc_now(), "Drift Pattern"),
                        )
                        ledger.db.execute(
                            """INSERT INTO trades
                            (signal_id,status,side,symbol,pattern,opened_utc,closed_utc,pnl_r)
                            VALUES (?,?,?,?,?,?,?,?)""",
                            (
                                signal_id, status, "BUY", "XAUUSD",
                                "Drift Pattern", "2026-01-01T00:00:00Z", "2026-01-01T01:00:00Z", pnl,
                            ),
                        )
                decision = DriftMonitor(
                    ledger, min_trades=2, min_expectancy_r=-1
                ).evaluate("Drift Pattern")
            finally:
                ledger.close()
        self.assertEqual(decision.sample_size, 2)
        self.assertEqual(decision.expectancy_r, 0.5)
        self.assertEqual(decision.win_rate, 50.0)

    def test_drift_monitor_rejects_invalid_thresholds(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger = TradeLedger(Path(folder) / "ledger.db")
            try:
                with self.assertRaises(ValueError):
                    DriftMonitor(ledger, min_trades=0)
                with self.assertRaises(ValueError):
                    DriftMonitor(ledger, min_win_rate=101)
            finally:
                ledger.close()

    def test_demo_report_rejects_outcome_for_blocked_signal(self):
        with tempfile.TemporaryDirectory() as folder:
            audit = Path(folder) / "audit.jsonl"
            outcomes = Path(folder) / "outcomes.csv"
            logger = AuditLogger(audit)
            logger.write(
                "signal_decision", {"trade_plan": {"approved": False}}
            )
            event_hash = json.loads(audit.read_text())["event_hash"]
            outcomes.write_text(
                f"event_hash,pnl_r\n{event_hash},5\n", encoding="utf-8"
            )
            report = build_report(audit, outcomes, min_outcomes=1)
        self.assertEqual(report["completed_outcomes"], 0)
        self.assertTrue(
            any("blocked signal" in error for error in report["data_errors"])
        )
        self.assertEqual(report["acceptance_status"], "NOT_READY")

    def test_demo_report_checks_audit_chain_before_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            audit = Path(folder) / "audit.jsonl"
            outcomes = Path(folder) / "outcomes.csv"
            logger = AuditLogger(audit)
            logger.write(
                "signal_decision",
                {"side": "BUY", "trade_plan": {"approved": True}},
            )
            record = json.loads(audit.read_text())
            record["side"] = "SELL"
            audit.write_text(json.dumps(record) + "\n")
            outcomes.write_text("event_hash,pnl_r\n", encoding="utf-8")
            report = build_report(audit, outcomes, min_outcomes=1)
        self.assertFalse(
            report["acceptance_gates"]["data_integrity"]["pass"]
        )
        self.assertTrue(
            any("hash mismatch" in error for error in report["data_errors"])
        )

    def test_demo_report_rejects_invalid_direct_configuration(self):
        with self.assertRaises(ValueError):
            build_report("missing", "missing", min_outcomes=0)
        with self.assertRaises(ValueError):
            build_report("missing", "missing", max_drawdown=math.nan)
        with self.assertRaises(ValueError):
            build_report(
                "missing", "missing", max_regime_concentration=1.1
            )

    def test_ledger_rejects_nonfinite_candle_volume(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger = TradeLedger(Path(folder) / "ledger.db")
            try:
                with self.assertRaises(ValueError):
                    ledger.record_candle(
                        "XAUUSD", "M5", "open", "close",
                        {
                            "Open": 100, "High": 101, "Low": 99,
                            "Close": 100, "Volume": math.nan,
                        },
                        [],
                    )
            finally:
                ledger.close()


if __name__ == "__main__":
    unittest.main()