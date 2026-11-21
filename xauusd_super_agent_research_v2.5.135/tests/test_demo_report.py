import csv
import json
import tempfile
import unittest
from pathlib import Path

from audit_log import AuditLogger
from demo_report import (
    bootstrap_mean_interval, build_report, wilson_interval,
)


class DemoReportTests(unittest.TestCase):
    def test_report_enforces_preregistered_statistical_gates(self):
        with tempfile.TemporaryDirectory() as folder:
            audit = Path(folder) / "audit.jsonl"
            outcomes = Path(folder) / "outcomes.csv"
            logger = AuditLogger(audit, rule_version="super-agent-2.5.1")
            for index, (regime, side) in enumerate(
                (("TREND", "BUY"), ("TREND", "BUY"),
                 ("RANGE", "SELL"), ("RANGE", "SELL"))
            ):
                logger.write("signal_decision", {
                    "side": side,
                    "grade": "A",
                    "filter_context": {
                        "regime": {"name": regime},
                        "session": {"name": "LONDON"},
                    },
                    "trade_plan": {"approved": True},
                })
            events = [
                json.loads(line) for line in audit.read_text().splitlines()
            ]
            with outcomes.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(
                    handle, fieldnames=["event_hash", "pnl_r"]
                )
                writer.writeheader()
                for event, value in zip(events, (2.0, 2.0, 1.0, -0.5)):
                    writer.writerow({
                        "event_hash": event["event_hash"],
                        "pnl_r": value,
                    })
            report = build_report(
                audit,
                outcomes,
                min_outcomes=4,
                max_drawdown=1.0,
                max_regime_concentration=0.90,
                bootstrap_seed=7,
            )
            self.assertEqual(report["acceptance_status"], "PASS")
            self.assertEqual(report["overall"]["win_rate_pct"], 75.0)
            self.assertEqual(report["overall"]["max_drawdown_r"], 0.5)
            self.assertEqual(
                len(report["overall"]["expectancy_ci95_bootstrap"]), 2
            )

    def test_unknown_and_duplicate_outcomes_fail_data_integrity(self):
        with tempfile.TemporaryDirectory() as folder:
            audit = Path(folder) / "audit.jsonl"
            outcomes = Path(folder) / "outcomes.csv"
            logger = AuditLogger(
                audit, rule_version="super-agent-2.5.1"
            )
            logger.write(
                "signal_decision", {"trade_plan": {"approved": True}}
            )
            known = json.loads(audit.read_text())["event_hash"]
            outcomes.write_text(
                f"event_hash,pnl_r\n{known},1\n{known},1\nunknown,2\n",
                encoding="utf-8",
            )
            report = build_report(audit, outcomes, min_outcomes=1)
            self.assertEqual(report["acceptance_status"], "NOT_READY")
            self.assertFalse(
                report["acceptance_gates"]["data_integrity"]["pass"]
            )
            self.assertEqual(len(report["data_errors"]), 2)

    def test_audit_logger_defaults_to_current_rule_version(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "audit.jsonl"
            logger = AuditLogger(path)
            logger.write("test", {"value": 1})
            record = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(record["rule_version"], "super-agent-2.5.138")
            self.assertEqual(len(record["event_hash"]), 64)

    def test_statistical_helpers_reject_invalid_inputs(self):
        with self.assertRaises(ValueError):
            wilson_interval(2, 1)
        with self.assertRaises(ValueError):
            bootstrap_mean_interval([1.0], samples=1)


if __name__ == "__main__":
    unittest.main()