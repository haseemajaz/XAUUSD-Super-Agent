import json
import math
import tempfile
import threading
import unittest
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from audit_log import AuditLogger
from health_monitor import HealthMonitor
from news_gate import NewsGate
from trade_checker import TradeChecker
from trade_ledger import TradeLedger


UTC = timezone.utc


def _pattern(name="operational"):
    return SimpleNamespace(
        timeframe="M5",
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
        name=name,
        signal="BUY",
        confidence=80.0,
        _grade="A",
        entry=100.0,
        stop_loss=99.0,
        take_profit=102.0,
    )


def _plan():
    return SimpleNamespace(
        approved=True,
        reason="approved",
        entry=100.0,
        stop_loss=99.0,
        take_profit=102.0,
        lots=0.01,
        risk_amount=5.0,
        risk_pct=0.5,
    )


class V257OperationalIntegrityTests(unittest.TestCase):
    def test_audit_log_is_chained_and_tampering_is_detected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "audit.jsonl"
            logger = AuditLogger(path)
            logger.write("one", {"value": 1})
            logger.write("two", {"value": 2})
            verification = AuditLogger.verify(path)
            self.assertTrue(verification["valid"])
            self.assertEqual(verification["records"], 2)
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            self.assertEqual(
                rows[1]["previous_event_hash"], rows[0]["event_hash"]
            )
            rows[0]["value"] = 99
            path.write_text(
                "\n".join(json.dumps(row) for row in rows) + "\n"
            )
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                AuditLogger.verify(path)

    def test_separate_loggers_share_a_process_lock(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "audit.jsonl"
            first = AuditLogger(path)
            second = AuditLogger(path)
            threads = [
                threading.Thread(
                    target=(first if i % 2 else second).write,
                    args=("event", {"index": i}),
                )
                for i in range(20)
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            result = AuditLogger.verify(path)
        self.assertEqual(result["records"], 20)

    def test_missing_news_source_is_explicit_and_can_fail_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            missing = Path(folder) / "missing.csv"
            now = datetime(2026, 1, 1, tzinfo=UTC)
            permissive = NewsGate.from_csv(missing).evaluate(now)
            self.assertFalse(permissive.source_available)
            self.assertFalse(permissive.blocked)
            strict = NewsGate.from_csv(
                missing, fail_closed_if_unavailable=True
            ).evaluate(now)
            self.assertFalse(strict.source_available)
            self.assertTrue(strict.blocked)
            self.assertIn("unavailable", strict.reason)

    def test_health_monitor_rejects_invalid_thresholds_and_cycles(self):
        with self.assertRaises(ValueError):
            HealthMonitor(max_tick_age_seconds=math.nan)
        health = HealthMonitor()
        with self.assertRaises(ValueError):
            health.cycle(-1)
        with self.assertRaises(ValueError):
            health.tick("2026-01-01")

    def test_trade_checker_rejects_invalid_expiry_configuration(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger = TradeLedger(Path(folder) / "ledger.db")
            try:
                with self.assertRaises(ValueError):
                    TradeChecker(ledger, expiry_hours=0)
            finally:
                ledger.close()

    def test_trade_checker_closes_invalid_stored_geometry_once(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger = TradeLedger(Path(folder) / "ledger.db")
            try:
                pattern = _pattern()
                signal_id = ledger.record_signal(
                    "XAUUSD", pattern, _plan(), {}
                )
                trade_id = ledger.open_paper_trade(
                    signal_id, "XAUUSD", pattern, _plan()
                )
                with ledger.db:
                    ledger.db.execute(
                        "UPDATE trades SET stop_loss=101 WHERE id=?",
                        (trade_id,),
                    )
                TradeChecker(ledger).check_tick(
                    {"bid": 100.0, "ask": 100.2}
                )
                row = ledger.db.execute(
                    "SELECT status,close_reason FROM trades WHERE id=?",
                    (trade_id,),
                ).fetchone()
            finally:
                ledger.close()
        self.assertEqual(row["status"], "ERROR")
        self.assertIn("geometry", row["close_reason"])

    def test_trade_checker_rejects_future_open_timestamp(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger = TradeLedger(Path(folder) / "ledger.db")
            try:
                pattern = _pattern("future")
                signal_id = ledger.record_signal(
                    "XAUUSD", pattern, _plan(), {}
                )
                trade_id = ledger.open_paper_trade(
                    signal_id, "XAUUSD", pattern, _plan()
                )
                TradeChecker(ledger).check_tick(
                    {"bid": 100.0, "ask": 100.2},
                    checked_at=datetime(2020, 1, 1, tzinfo=UTC),
                )
                row = ledger.db.execute(
                    "SELECT status,close_reason FROM trades WHERE id=?",
                    (trade_id,),
                ).fetchone()
            finally:
                ledger.close()
        self.assertEqual(row["status"], "ERROR")
        self.assertIn("future", row["close_reason"])

    def test_ledger_rejects_newer_schema_before_migration(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "future.db"
            db = sqlite3.connect(path)
            db.execute("PRAGMA user_version=999")
            db.close()
            with self.assertRaisesRegex(RuntimeError, "newer"):
                TradeLedger(path)


if __name__ == "__main__":
    unittest.main()