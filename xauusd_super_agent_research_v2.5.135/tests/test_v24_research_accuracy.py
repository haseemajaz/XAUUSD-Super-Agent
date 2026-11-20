import unittest
from types import SimpleNamespace

import numpy as np
import pandas as pd

from event_backtester import BacktestConfig, EventBacktester
from calibration import BinnedCalibrator
from data_manager import inspect_quality
from trade_logic import evaluate_trade_logic
from walk_forward import run_walk_forward


def pattern(side="BUY", confidence=80, entry=100, stop=99, target=102):
    return SimpleNamespace(
        signal=side,
        confidence=confidence,
        entry=entry,
        stop_loss=stop,
        take_profit=target,
        name="v24-pattern",
    )


class V24ResearchAccuracyTests(unittest.TestCase):
    def frame(self, rows=80):
        close = np.linspace(100, 104, rows)
        return pd.DataFrame(
            {
                "Open": close,
                "High": close + 0.4,
                "Low": close - 0.4,
                "Close": close,
                "Spread": np.linspace(0.1, 0.3, rows),
            },
            index=pd.date_range(
                "2025-01-01", periods=rows, freq="15min", tz="UTC"
            ),
        )

    def test_structural_mode_preserves_levels(self):
        df = self.frame(4)
        df.iloc[2, df.columns.get_loc("Open")] = 100.5
        df.iloc[2, df.columns.get_loc("Low")] = 100.2
        cfg = BacktestConfig(
            warmup_bars=2,
            spread=0,
            slippage=0,
            max_hold_bars=1,
            entry_level_mode="structural",
        )
        trade = EventBacktester(cfg).run(df, lambda _: [pattern()])[0]
        self.assertEqual(trade.stop_loss, 99.0)
        self.assertEqual(trade.take_profit, 102.0)
        self.assertEqual(trade.entry, 100.5)

    def test_per_bar_spread_is_used(self):
        df = self.frame(4)
        df.iloc[2, df.columns.get_loc("Spread")] = 0.8
        cfg = BacktestConfig(
            warmup_bars=2,
            spread=0.1,
            spread_column="Spread",
            slippage=0,
            max_hold_bars=1,
        )
        trade = EventBacktester(cfg).run(df, lambda _: [pattern()])[0]
        self.assertAlmostEqual(trade.entry, float(df["Open"].iloc[2]) + 0.4)

    def test_signal_bounds_keep_prior_history(self):
        df = self.frame(12)
        seen = []

        def signal_fn(history):
            seen.append(len(history))
            return []

        cfg = BacktestConfig(warmup_bars=3)
        EventBacktester(cfg).run(
            df, signal_fn, signal_start=8, signal_end=9
        )
        self.assertEqual(seen, [9, 10])

    def test_ambiguous_skip_is_censored_not_silently_deleted(self):
        df = self.frame(4)
        df.iloc[2, df.columns.get_loc("Open")] = 100.0
        df.iloc[2, df.columns.get_loc("High")] = 103.0
        df.iloc[2, df.columns.get_loc("Low")] = 98.0
        cfg = BacktestConfig(
            warmup_bars=2, spread=0, slippage=0,
            max_hold_bars=1, same_bar_policy="skip",
        )
        records = EventBacktester(cfg).run(df, lambda _: [pattern()])
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].exit_reason, "AMBIGUOUS_SAME_BAR")
        self.assertIsNone(records[0].pnl_r)

    def test_trade_logic_never_uses_detector_confidence_as_probability(self):
        decision = evaluate_trade_logic(
            pattern(confidence=95),
            spread=0.1,
            atr=2.0,
            session={"quality": "GOOD"},
            volatility={"regime": "NORMAL"},
            mtf={"label": "ALIGNED", "alignment_score": 0.8},
        )
        self.assertEqual(decision.status, "BLOCKED")
        self.assertIsNone(decision.expected_value_r)
        self.assertIn(
            "No out-of-sample calibrated probability", decision.blockers
        )

    def test_trade_logic_cost_adjusts_breakeven_and_ev(self):
        vote = SimpleNamespace(
            side="BUY", agreeing_groups=2, score=0.7
        )
        decision = evaluate_trade_logic(
            pattern(),
            vote_result=vote,
            spread=0.2,
            slippage_per_side=0.05,
            atr=2.0,
            session={"quality": "GOOD"},
            volatility={"regime": "NORMAL"},
            mtf={"label": "ALIGNED", "alignment_score": 0.8},
            calibrated_probability=0.60,
        )
        self.assertEqual(decision.status, "QUALIFIED")
        self.assertGreater(decision.breakeven_probability, 1 / 3)
        self.assertGreater(decision.expected_value_r, 0)

    def test_trade_logic_can_use_conservative_calibration_bound(self):
        vote = SimpleNamespace(side="BUY", agreeing_groups=2, score=0.7)
        point = evaluate_trade_logic(
            pattern(), vote_result=vote, spread=0.1, atr=2.0,
            session={"quality": "GOOD"},
            volatility={"regime": "NORMAL"},
            mtf={"label": "ALIGNED", "alignment_score": 0.8},
            calibrated_probability=0.65,
        )
        conservative = evaluate_trade_logic(
            pattern(), vote_result=vote, spread=0.1, atr=2.0,
            session={"quality": "GOOD"},
            volatility={"regime": "NORMAL"},
            mtf={"label": "ALIGNED", "alignment_score": 0.8},
            calibrated_probability=0.65,
            calibrated_probability_lower_bound=0.52,
        )
        self.assertLess(
            conservative.expected_value_r, point.expected_value_r
        )

    def test_walk_forward_reports_selection_diagnostics(self):
        df = self.frame(70)

        def no_signals(_):
            return []

        reports = run_walk_forward(
            df,
            no_signals,
            BacktestConfig(warmup_bars=5),
            confidence_candidates=(70.0, 80.0),
            train_bars=40,
            test_bars=20,
        )
        self.assertEqual(len(reports), 1)
        self.assertTrue(reports[0]["selection_fallback_used"])
        self.assertEqual(len(reports[0]["candidate_diagnostics"]), 2)

    def test_calibration_exposes_uncertainty_and_sample_size(self):
        calibrator = BinnedCalibrator().fit(
            [{"confidence": 80, "won": i < 12} for i in range(20)]
        )
        estimate = calibrator.predict_estimate(80)
        self.assertTrue(estimate.adequate_sample)
        self.assertLess(estimate.lower_bound, estimate.probability)
        self.assertGreater(estimate.upper_bound, estimate.probability)

    def test_weekend_closure_is_not_reported_as_missing_history(self):
        idx = pd.to_datetime(
            ["2025-01-03T20:45:00Z", "2025-01-03T21:00:00Z",
             "2025-01-05T23:00:00Z", "2025-01-05T23:15:00Z"]
        )
        df = pd.DataFrame(
            {
                "Open": [100] * 4, "High": [101] * 4,
                "Low": [99] * 4, "Close": [100] * 4,
            },
            index=idx,
        )
        quality = inspect_quality(df, "M15")
        self.assertEqual(quality.missing_intervals, 0)
        self.assertGreater(quality.scheduled_closure_intervals, 0)


if __name__ == "__main__":
    unittest.main()