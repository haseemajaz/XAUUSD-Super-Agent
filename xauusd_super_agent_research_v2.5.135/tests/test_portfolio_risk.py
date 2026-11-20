import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from portfolio_risk import PortfolioRiskGuard, PortfolioRiskConfig
from trade_ledger import TradeLedger, utc_now


class PortfolioRiskTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ledger = TradeLedger(Path(self.tmp.name) / "ledger.db")
        self.addCleanup(self.ledger.close)
        self.plan = SimpleNamespace(approved=True, risk_pct=0.5)

    def add_trade(self, key, status="OPEN", risk_pct=0.5, pnl_r=None):
        with self.ledger.db:
            self.ledger.db.execute(
                "INSERT INTO signals(signal_id,created_utc) VALUES (?,?)",
                (key, utc_now()),
            )
            self.ledger.db.execute("""
              INSERT INTO trades
              (signal_id,status,side,symbol,opened_utc,risk_pct,pnl_r,session,closed_utc)
              VALUES (?,?,?,?,?,?,?,?,?)
            """, (
                key, status, "BUY", "XAUUSD", utc_now(), risk_pct, pnl_r,
                "NEW_YORK", utc_now() if status != "OPEN" else None,
            ))

    def test_blocks_excess_open_risk(self):
        self.add_trade("a", risk_pct=0.75)
        result = PortfolioRiskGuard(self.ledger).evaluate(self.plan)
        self.assertFalse(result.allowed)
        self.assertIn("Open risk", result.reason)

    def test_blocks_weekly_loss_limit(self):
        self.add_trade("loss", status="LOSS", risk_pct=0.5, pnl_r=-8.0)
        result = PortfolioRiskGuard(self.ledger).evaluate(self.plan)
        self.assertFalse(result.allowed)
        self.assertIn("Weekly loss", result.reason)

    def test_allows_clean_portfolio(self):
        result = PortfolioRiskGuard(
            self.ledger, PortfolioRiskConfig(max_trades_per_session=10)
        ).evaluate(self.plan, datetime.now(timezone.utc))
        self.assertTrue(result.allowed)


if __name__ == "__main__":
    unittest.main()