import math
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from audit_log import AuditLogger
from news_gate import NewsEvent, NewsGate
from portfolio_risk import PortfolioRiskConfig, PortfolioRiskGuard
from signal_lifecycle import evaluate_signal
from trade_ledger import TradeLedger, utc_now


UTC = timezone.utc


def _pattern():
    return SimpleNamespace(
        timeframe="M5",
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
        name="state audit",
        signal="BUY",
        confidence=80.0,
        _grade="A",
        entry=100.0,
        stop_loss=99.0,
        take_profit=102.0,
        ptype=SimpleNamespace(value="CHART"),
    )


def _plan(approved=True, risk_pct=0.5):
    return SimpleNamespace(
        approved=approved,
        reason="approved" if approved else "blocked",
        entry=100.0,
        stop_loss=99.0,
        take_profit=102.0,
        lots=0.01,
        risk_amount=5.0,
        risk_pct=risk_pct,
    )


class V256StateIntegrityTests(unittest.TestCase):
    def lifecycle(self, **updates):
        now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
        values = {
            "direction": "BULLISH",
            "entry": 100.0,
            "stop_loss": 99.0,
            "take_profit": 102.0,
            "market_price": 100.1,
            "timeframe": "M5",
            "signal_time": now - timedelta(minutes=1),
            "as_of": now,
        }
        values.update(updates)
        return evaluate_signal(**values)

    def test_lifecycle_rejects_future_missing_and_unknown_time(self):
        now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
        self.assertEqual(
            self.lifecycle(signal_time=now + timedelta(seconds=1))["status"],
            "INVALID",
        )
        self.assertEqual(self.lifecycle(signal_time=None)["status"], "INVALID")
        self.assertEqual(self.lifecycle(timeframe="M7")["status"], "INVALID")

    def test_lifecycle_normalizes_numeric_threshold_strings(self):
        result = self.lifecycle(min_live_rr="1.0", max_adverse_r="0.5")
        self.assertTrue(result["accepted"])

    def test_portfolio_configuration_and_plan_risk_are_validated(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger = TradeLedger(Path(folder) / "ledger.db")
            self.addCleanup(ledger.close)
            with self.assertRaises(ValueError):
                PortfolioRiskGuard(
                    ledger, PortfolioRiskConfig(max_open_trades=0)
                )
            decision = PortfolioRiskGuard(ledger).evaluate(
                _plan(risk_pct=math.nan),
                datetime(2026, 1, 1, tzinfo=UTC),
            )
            self.assertFalse(decision.allowed)
            self.assertIn("risk percentage", decision.reason)

    def test_portfolio_blocks_legacy_open_trade_with_missing_risk(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger = TradeLedger(Path(folder) / "ledger.db")
            try:
                with ledger.db:
                    ledger.db.execute(
                        "INSERT INTO signals(signal_id,created_utc) VALUES (?,?)",
                        ("legacy", utc_now()),
                    )
                    ledger.db.execute(
                        """INSERT INTO trades
                        (signal_id,status,side,symbol,opened_utc,risk_pct)
                        VALUES (?,?,?,?,?,NULL)""",
                        ("legacy", "OPEN", "BUY", "XAUUSD", utc_now()),
                    )
                result = PortfolioRiskGuard(ledger).evaluate(
                    _plan(), datetime(2026, 1, 1, tzinfo=UTC)
                )
            finally:
                ledger.close()
        self.assertFalse(result.allowed)
        self.assertIn("missing risk", result.reason)

    def test_news_gate_rejects_nonfinite_window_and_invalid_asof(self):
        event = NewsEvent(
            datetime(2026, 1, 1, tzinfo=UTC), "USD", "HIGH", "event"
        )
        with self.assertRaises(ValueError):
            NewsGate([event], minutes_before=math.nan)
        gate = NewsGate([event])
        with self.assertRaises(ValueError):
            gate.evaluate("2026-01-01")

    def test_audit_payload_cannot_override_lineage_or_store_nan(self):
        with tempfile.TemporaryDirectory() as folder:
            logger = AuditLogger(Path(folder) / "audit.jsonl")
            with self.assertRaises(ValueError):
                logger.write("test", {"rule_version": "forged"})
            with self.assertRaises(ValueError):
                logger.write("test", {"value": math.nan})

    def test_duplicate_trade_open_and_double_close_are_noops(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger = TradeLedger(Path(folder) / "ledger.db")
            try:
                pattern = _pattern()
                plan = _plan()
                signal_id = ledger.record_signal("XAUUSD", pattern, plan, {})
                trade_id = ledger.open_paper_trade(
                    signal_id, "XAUUSD", pattern, plan
                )
                self.assertIsNotNone(trade_id)
                self.assertIsNone(
                    ledger.open_paper_trade(
                        signal_id, "XAUUSD", pattern, plan
                    )
                )
                self.assertTrue(
                    ledger.close_trade(trade_id, "WIN", 102.0, 2.0, "target")
                )
                self.assertFalse(
                    ledger.close_trade(trade_id, "LOSS", 99.0, -1.0, "rewrite")
                )
                self.assertFalse(
                    ledger.update_check(trade_id, 101.0, 1.0, 0.0, "late")
                )
                row = ledger.db.execute(
                    "SELECT status,pnl_r FROM trades WHERE id=?", (trade_id,)
                ).fetchone()
            finally:
                ledger.close()
        self.assertEqual(row["status"], "WIN")
        self.assertEqual(row["pnl_r"], 2.0)

    def test_signal_rerecord_updates_decision_before_open(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger = TradeLedger(Path(folder) / "ledger.db")
            try:
                pattern = _pattern()
                signal_id = ledger.record_signal(
                    "XAUUSD", pattern, _plan(False), {}
                )
                self.assertIsNone(
                    ledger.open_paper_trade(
                        signal_id, "XAUUSD", pattern, _plan(True)
                    )
                )
                ledger.record_signal("XAUUSD", pattern, _plan(True), {})
                trade_id = ledger.open_paper_trade(
                    signal_id, "XAUUSD", pattern, _plan(True)
                )
                approved = ledger.db.execute(
                    "SELECT approved FROM signals WHERE signal_id=?",
                    (signal_id,),
                ).fetchone()["approved"]
            finally:
                ledger.close()
        self.assertEqual(approved, 1)
        self.assertIsNotNone(trade_id)


if __name__ == "__main__":
    unittest.main()