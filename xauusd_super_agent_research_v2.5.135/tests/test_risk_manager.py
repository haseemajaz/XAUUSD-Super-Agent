import unittest
import tempfile
from pathlib import Path
from types import SimpleNamespace

from risk_manager import RiskConfig, RiskManager


SPEC = {
    "trade_tick_size": 0.01,
    "trade_tick_value": 1.0,
    "trade_tick_value_loss": 1.0,
    "volume_min": 0.01,
    "volume_max": 100.0,
    "volume_step": 0.01,
}


def pattern(side="BUY", grade="A", entry=3000, stop=2990, target=3020):
    return SimpleNamespace(
        signal=side,
        _grade=grade,
        entry=entry,
        stop_loss=stop,
        take_profit=target,
        rr=abs(target-entry)/abs(entry-stop),
    )


class RiskManagerTests(unittest.TestCase):
    def test_rejects_negative_spread(self):
        with tempfile.TemporaryDirectory() as tmp:
            manager = RiskManager(state_path=Path(tmp) / "state.json")
            plan = manager.build_plan(
                pattern("BUY"), symbol="XAUUSD", equity=10000,
                spread=-0.1, symbol_spec=SPEC,
            )
            self.assertFalse(plan.approved)
            self.assertIn("negative", plan.reason.lower())

    def test_blocks_invalid_saved_anchor(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            path.write_text('{"day":"2026-01-01","day_start_equity":0}')
            manager = RiskManager(state_path=path)
            plan = manager.build_plan(
                pattern("BUY"), symbol="XAUUSD", equity=10000,
                spread=0.2, symbol_spec=SPEC,
            )
            self.assertFalse(plan.approved)
            self.assertIn("state", plan.reason.lower())

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = Path(self.tmp.name) / "risk_state.json"
        self.rm = RiskManager(RiskConfig(risk_pct=0.5), self.state)

    def test_sizes_with_broker_tick_value(self):
        plan = self.rm.build_plan(
            pattern(), symbol="XAUUSD", equity=10_000,
            spread=0.20, symbol_spec=SPEC,
        )
        self.assertTrue(plan.approved)
        self.assertEqual(plan.lots, 0.04)
        self.assertAlmostEqual(plan.risk_amount, 40.4, places=10)  # Unrounded internal risk; display formatting remains cents.

    def test_rejects_wrong_side_geometry(self):
        plan = self.rm.build_plan(
            pattern(side="SELL", stop=2990, target=3020),
            symbol="XAUUSD", equity=10_000, spread=0.20, symbol_spec=SPEC,
        )
        self.assertFalse(plan.approved)
        self.assertIn("geometry", plan.reason)

    def test_rejects_minimum_lot_if_it_breaks_budget(self):
        plan = self.rm.build_plan(
            pattern(entry=3000, stop=2900, target=3200),
            symbol="XAUUSD", equity=100, spread=0.20, symbol_spec=SPEC,
        )
        self.assertFalse(plan.approved)
        self.assertIn("Minimum lot", plan.reason)

    def test_rejects_wide_spread(self):
        plan = self.rm.build_plan(
            pattern(), symbol="XAUUSD", equity=10_000,
            spread=1.0, symbol_spec=SPEC,
        )
        self.assertFalse(plan.approved)
        self.assertIn("Spread", plan.reason)

    def test_daily_anchor_persists_across_restart(self):
        self.rm.build_plan(
            pattern(), symbol="XAUUSD", equity=10_000,
            spread=0.20, symbol_spec=SPEC,
        )
        restarted = RiskManager(RiskConfig(
            risk_pct=0.5, max_daily_loss_pct=2.0
        ), self.state)
        plan = restarted.build_plan(
            pattern(), symbol="XAUUSD", equity=9_700,
            spread=0.20, symbol_spec=SPEC,
        )
        self.assertFalse(plan.approved)
        self.assertIn("Daily equity loss", plan.reason)


if __name__ == "__main__":
    unittest.main()