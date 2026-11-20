import math
import unittest
from types import SimpleNamespace

import numpy as np
import pandas as pd

from calibration import HierarchicalBinnedCalibrator, calibration_metrics
from event_backtester import BacktestConfig, EventBacktester, summarize
from tick_replay import replay_trade, validate_ticks
from tick_replay_cli import load_ticks
from trade_logic import evaluate_trade_logic
from walk_forward import run_walk_forward
from risk_manager import RiskManager, RiskConfig
from pathlib import Path
import tempfile


def pattern(side="BUY", confidence=80, entry=100, stop=99, target=102):
    return SimpleNamespace(
        signal=side,
        confidence=confidence,
        entry=entry,
        stop_loss=stop,
        take_profit=target,
        name="v25-pattern",
        timeframe="M15",
        _grade="A",
        rr=abs(target - entry) / abs(entry - stop),
    )


class V25ValidationAndTickTests(unittest.TestCase):
    def bars(self, rows=12):
        close = np.full(rows, 100.0)
        return pd.DataFrame(
            {
                "Open": close,
                "High": close + 0.2,
                "Low": close - 0.2,
                "Close": close,
            },
            index=pd.date_range(
                "2025-01-01", periods=rows, freq="15min", tz="UTC"
            ),
        )

    def ticks(self, bid, ask):
        return pd.DataFrame(
            {"bid": bid, "ask": ask},
            index=pd.date_range(
                "2025-01-01", periods=len(bid), freq="1s", tz="UTC"
            ),
        )

    def test_incomplete_bar_horizon_is_censored(self):
        df = self.bars(4)
        cfg = BacktestConfig(
            warmup_bars=2, max_hold_bars=8, spread=0, slippage=0
        )
        records = EventBacktester(cfg).run(df, lambda _: [pattern()])
        self.assertEqual(records[0].exit_reason, "DATA_END")
        self.assertIsNone(records[0].pnl_r)
        stats = summarize(records)
        self.assertEqual(stats["trades"], 0)
        self.assertEqual(stats["censored"], 1)

    def test_tick_replay_uses_executable_bid_for_long_target(self):
        ticks = self.ticks(
            [99.9, 100.4, 102.1],
            [100.1, 100.6, 102.3],
        )
        result = replay_trade(
            ticks,
            side="BUY",
            entry_not_before=ticks.index[0],
            stop_loss=99,
            take_profit=102,
            exit_not_after=ticks.index[-1],
        )
        self.assertEqual(result.exit_reason, "TARGET")
        self.assertEqual(result.entry_price, 100.1)
        self.assertEqual(result.exit_price, 102.0)
        self.assertGreater(result.pnl_r, 0)

    def test_tick_replay_without_declared_horizon_censors_data_end(self):
        ticks = self.ticks([99.9, 100.0], [100.1, 100.2])
        result = replay_trade(
            ticks,
            side="BUY",
            entry_not_before=ticks.index[0],
            stop_loss=99,
            take_profit=102,
        )
        self.assertEqual(result.status, "CENSORED")
        self.assertEqual(result.exit_reason, "DATA_END")
        self.assertIsNone(result.pnl_r)

    def test_tick_validator_rejects_crossed_quotes(self):
        ticks = self.ticks([100.2], [100.1])
        with self.assertRaisesRegex(ValueError, "crossed"):
            validate_ticks(ticks)

    def test_tick_csv_loader_uses_millisecond_utc_time(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ticks.csv"
            path.write_text(
                "time_msc,bid,ask\n"
                "1735689600000,99.9,100.1\n"
                "1735689600250,100.0,100.2\n"
            )
            frame = load_ticks(path)
        self.assertEqual(str(frame.index.tz), "UTC")
        self.assertEqual(
            int((frame.index[1] - frame.index[0]).total_seconds() * 1000),
            250,
        )

    def test_calibration_metrics_match_direct_brier_calculation(self):
        rows = [
            {"probability": 0.8, "won": True},
            {"probability": 0.6, "won": False},
        ]
        result = calibration_metrics(rows, bins=5)
        expected = ((0.8 - 1) ** 2 + (0.6 - 0) ** 2) / 2
        self.assertAlmostEqual(result["brier_score"], expected)
        self.assertTrue(math.isfinite(result["log_loss"]))

    def test_hierarchical_calibration_uses_supported_group_and_backs_off(self):
        rows = [
            {
                "confidence": 80,
                "won": i < 24,
                "pattern": "breakout",
                "timeframe": "M15",
            }
            for i in range(30)
        ] + [
            {
                "confidence": 80,
                "won": False,
                "pattern": "sweep",
                "timeframe": "M5",
            }
            for _ in range(5)
        ]
        model = HierarchicalBinnedCalibrator(
            min_group_samples=20
        ).fit(rows)
        breakout = SimpleNamespace(
            name="breakout", timeframe="M15", confidence=80
        )
        sweep = SimpleNamespace(
            name="sweep", timeframe="M5", confidence=80
        )
        self.assertEqual(model.model_scope(breakout), '["breakout","M15"]')
        self.assertEqual(model.model_scope(sweep), "GLOBAL")
        self.assertGreater(
            model.predict_pattern(breakout),
            model.predict_pattern(sweep),
        )

    def test_walk_forward_declares_multiple_testing_adjustment(self):
        df = self.bars(70)
        reports = run_walk_forward(
            df,
            lambda _: [],
            BacktestConfig(warmup_bars=5, max_hold_bars=3),
            confidence_candidates=(70, 75, 80),
            train_bars=40,
            test_bars=20,
            declared_trials=6,
        )
        report = reports[0]
        self.assertEqual(report["declared_trials"], 6)
        self.assertGreater(report["selection_z_score"], 1.0)
        self.assertIn("test_calibration", report)
        self.assertEqual(report["test_calibration"]["samples"], 0)

    def test_trade_logic_blocks_stale_feed_and_large_cost_to_risk(self):
        vote = SimpleNamespace(
            side="BUY", agreeing_groups=2, score=0.8
        )
        decision = evaluate_trade_logic(
            pattern(entry=100, stop=99.8, target=100.6),
            vote_result=vote,
            spread=0.10,
            slippage_per_side=0.02,
            atr=2.0,
            session={"quality": "GOOD"},
            volatility={"regime": "NORMAL"},
            mtf={"label": "ALIGNED", "alignment_score": 0.8},
            calibrated_probability=0.7,
            calibration_samples=50,
            data_age_seconds=90,
            max_data_age_seconds=30,
            bar_closed=True,
        )
        self.assertEqual(decision.status, "BLOCKED")
        self.assertTrue(
            any("Feed age" in item for item in decision.blockers)
        )
        self.assertTrue(
            any("Round-trip cost" in item for item in decision.blockers)
        )

    def test_trade_logic_requires_declared_calibration_support(self):
        vote = SimpleNamespace(
            side="BUY", agreeing_groups=2, score=0.8
        )
        decision = evaluate_trade_logic(
            pattern(),
            vote_result=vote,
            spread=0.05,
            atr=2.0,
            session={"quality": "GOOD"},
            volatility={"regime": "NORMAL"},
            mtf={"label": "ALIGNED", "alignment_score": 0.8},
            calibrated_probability=0.7,
            calibration_samples=8,
            min_calibration_samples=30,
        )
        self.assertEqual(decision.status, "BLOCKED")
        self.assertTrue(
            any("Calibration sample" in item for item in decision.blockers)
        )

    def test_risk_manager_enforces_broker_stop_level(self):
        spec = {
            "trade_tick_size": 0.01,
            "trade_tick_value": 1.0,
            "volume_min": 0.01,
            "volume_max": 10.0,
            "volume_step": 0.01,
            "point": 0.01,
            "trade_stops_level": 50,
        }
        with tempfile.TemporaryDirectory() as folder:
            manager = RiskManager(
                RiskConfig(min_rr=1.0),
                Path(folder) / "risk.json",
            )
            plan = manager.build_plan(
                pattern(entry=100, stop=99.7, target=100.9),
                symbol="XAUUSD",
                equity=10_000,
                spread=0.02,
                symbol_spec=spec,
            )
        self.assertFalse(plan.approved)
        self.assertIn("broker minimum", plan.reason)

    def test_risk_manager_rejects_off_tick_levels(self):
        spec = {
            "trade_tick_size": 0.05,
            "trade_tick_value": 1.0,
            "volume_min": 0.01,
            "volume_max": 10.0,
            "volume_step": 0.01,
        }
        with tempfile.TemporaryDirectory() as folder:
            manager = RiskManager(
                RiskConfig(min_rr=1.0),
                Path(folder) / "risk.json",
            )
            plan = manager.build_plan(
                pattern(entry=100.03, stop=99.03, target=102.03),
                symbol="XAUUSD",
                equity=10_000,
                spread=0.02,
                symbol_spec=spec,
            )
        self.assertFalse(plan.approved)
        self.assertIn("tick size", plan.reason)


if __name__ == "__main__":
    unittest.main()