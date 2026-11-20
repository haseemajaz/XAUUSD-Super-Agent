import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from drift_monitor import DriftMonitor
from health_monitor import HealthMonitor
from trade_ledger import TradeLedger, utc_now


class DriftHealthTests(unittest.TestCase):
    def test_negative_strategy_is_quarantined(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = TradeLedger(Path(tmp) / "db.sqlite")
            with ledger.db:
                for i in range(20):
                    ledger.db.execute("""
                      INSERT INTO signals (signal_id,created_utc,pattern)
                      VALUES (?,?,?)
                    """, (f"s{i}", utc_now(), "Weak Pattern"))
                    ledger.db.execute("""
                      INSERT INTO trades
                      (signal_id,status,side,symbol,pattern,opened_utc,closed_utc,pnl_r)
                      VALUES (?,?,?,?,?,?,?,?)
                    """, (f"s{i}", "LOSS", "BUY", "XAUUSD",
                          "Weak Pattern", "2026-01-01T00:00:00Z", "2026-01-01T01:00:00Z", -1.0))
            result = DriftMonitor(ledger, min_trades=20).evaluate("Weak Pattern")
            self.assertTrue(result.quarantined)
            ledger.close()

    def test_health_reports_initial_stale_feed(self):
        health = HealthMonitor().snapshot()
        self.assertFalse(health["healthy"])
        self.assertIn("tick feed stale", health["issues"])

    def test_health_uses_observed_tick_timestamp(self):
        health = HealthMonitor(max_tick_age_seconds=30)
        health.tick(datetime.now(timezone.utc) - timedelta(minutes=2))
        snapshot = health.snapshot()
        self.assertFalse(snapshot["healthy"])
        self.assertIn("tick feed stale", snapshot["issues"])


if __name__ == "__main__":
    unittest.main()