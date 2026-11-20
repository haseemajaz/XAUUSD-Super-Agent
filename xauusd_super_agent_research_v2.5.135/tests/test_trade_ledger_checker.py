import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
import pandas as pd

from candle_logic import evaluate_candle_logics
from trade_checker import TradeChecker
from trade_ledger import TradeLedger


class LedgerCheckerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ledger = TradeLedger(Path(self.tmp.name) / "ledger.db")
        self.addCleanup(self.ledger.close)

    def pattern(self):
        return SimpleNamespace(
            timeframe="M15", timestamp=datetime.now(timezone.utc),
            name="Unit Pattern", signal="BUY", confidence=80,
            _grade="A", entry=100.0, stop_loss=99.0, take_profit=102.0,
        )

    def plan(self):
        return SimpleNamespace(
            approved=True, reason="approved", entry=100.0,
            stop_loss=99.0, take_profit=102.0, lots=0.01,
            risk_amount=1.0, risk_pct=0.5,
        )

    def test_candle_logic_and_trade_lifecycle_are_persisted(self):
        idx = pd.date_range("2025-01-01", periods=3, freq="15min", tz="UTC")
        df = pd.DataFrame({
            "Open": [100, 100, 99.5], "High": [101, 100.5, 101.5],
            "Low": [99, 99.5, 99.4], "Close": [100.2, 99.7, 101.2],
            "Volume": [100, 120, 150],
        }, index=idx)
        evaluations = evaluate_candle_logics(df)
        self.ledger.record_candle(
            "XAUUSD", "M15", idx[-1], idx[-1] + pd.Timedelta(minutes=15),
            df.iloc[-1], evaluations,
        )
        pattern = self.pattern()
        plan = self.plan()
        signal_id = self.ledger.record_signal("XAUUSD", pattern, plan, {})
        trade_id = self.ledger.open_paper_trade(
            signal_id, "XAUUSD", pattern, plan
        )
        checker = TradeChecker(self.ledger)
        checker.check_tick({"bid": 101.1, "ask": 101.2})
        events = self.ledger.db.execute(
            "SELECT event_type FROM trade_events WHERE trade_id=?", (trade_id,)
        ).fetchall()
        self.assertIn("BREAKEVEN_ELIGIBLE", {x["event_type"] for x in events})
        checker.check_tick({"bid": 102.1, "ask": 102.2})
        trade = self.ledger.db.execute(
            "SELECT * FROM trades WHERE id=?", (trade_id,)
        ).fetchone()
        self.assertEqual(trade["status"], "WIN")
        self.assertGreaterEqual(trade["mfe_r"], 2.0)
        self.assertGreaterEqual(trade["mae_r"], 0.0)
        self.assertEqual(self.ledger.summary()["candles"], 1)
        self.assertEqual(
            self.ledger.summary()["logic_evaluations"], len(evaluations)
        )


if __name__ == "__main__":
    unittest.main()