import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from calibration import (
    BinnedCalibrator, HierarchicalBinnedCalibrator,
    calibration_metrics,
)
from event_backtester import BacktestConfig, EventBacktester, summarize
from portfolio_risk import session_name
from risk_manager import RiskConfig, RiskManager
from tick_replay import replay_trade
from walk_forward import run_walk_forward


def pattern(entry=100.0, stop=99.0, target=102.0):
    return SimpleNamespace(
        signal="BUY",
        confidence=80,
        entry=entry,
        stop_loss=stop,
        take_profit=target,
        name="bugfix-pattern",
        timeframe="M15",
        _grade="A",
        rr=abs(target - entry) / abs(entry - stop),
    )


def bars(rows=6, tz="UTC"):
    index = pd.date_range(
        "2025-01-01", periods=rows, freq="15min", tz=tz
    )
    return pd.DataFrame(
        {
            "Open": [100.0] * rows,
            "High": [103.0] * rows,
            "Low": [99.5] * rows,
            "Close": [101.0] * rows,
        },
        index=index,
    )


class V251BugfixTests(unittest.TestCase):
    def test_win_rate_excludes_censored_records_from_denominator(self):
        records = [
            SimpleNamespace(pnl_r=1.0, exit_reason="TARGET"),
            SimpleNamespace(pnl_r=None, exit_reason="DATA_END"),
        ]
        result = summarize(records)
        self.assertEqual(result["trades"], 1)
        self.assertEqual(result["win_rate"], 100.0)

    def test_target_limit_is_not_degraded_by_slippage(self):
        index = pd.date_range(
            "2025-01-01", periods=2, freq="1s", tz="UTC"
        )
        ticks = pd.DataFrame(
            {"bid": [99.9, 102.2], "ask": [100.1, 102.4]},
            index=index,
        )
        result = replay_trade(
            ticks,
            side="BUY",
            entry_not_before=index[0],
            stop_loss=99,
            take_profit=102,
            exit_not_after=index[-1],
            slippage_per_side=0.1,
        )
        self.assertEqual(result.exit_reason, "TARGET")
        self.assertEqual(result.exit_price, 102.0)

    def test_backtester_rejects_bad_cost_and_spread_data(self):
        with self.assertRaisesRegex(ValueError, "spread"):
            EventBacktester(
                BacktestConfig(warmup_bars=2, spread=-0.1)
            ).run(bars(), lambda _: [])
        frame = bars()
        frame["Spread"] = [0.1, 0.1, -0.2, 0.1, 0.1, 0.1]
        with self.assertRaisesRegex(ValueError, "Invalid spread"):
            EventBacktester(BacktestConfig(
                warmup_bars=2,
                spread_column="Spread",
            )).run(frame, lambda _: [pattern()])

    def test_backtester_requires_timezone_aware_valid_ohlc(self):
        frame = bars(tz=None)
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            EventBacktester(
                BacktestConfig(warmup_bars=2)
            ).run(frame, lambda _: [])

    def test_sparse_calibration_cannot_release_test_signal(self):
        rows = [
            {
                "confidence": 80,
                "won": True,
                "pattern": "bugfix-pattern",
                "timeframe": "M15",
            }
            for _ in range(5)
        ]
        calibrator = HierarchicalBinnedCalibrator().fit(rows)
        config = BacktestConfig(
            warmup_bars=2,
            spread=0,
            slippage=0,
            min_calibration_samples=20,
        )
        result = EventBacktester(config, calibrator).run(
            bars(), lambda _: [pattern()]
        )
        self.assertEqual(result, [])

    def test_calibration_and_fold_inputs_are_validated(self):
        with self.assertRaisesRegex(ValueError, "bins"):
            calibration_metrics([], bins=0)
        with self.assertRaisesRegex(ValueError, "train_bars"):
            run_walk_forward(
                bars(20),
                lambda _: [],
                BacktestConfig(warmup_bars=10),
                train_bars=10,
                test_bars=5,
            )
        with self.assertRaisesRegex(ValueError, "calibration row"):
            BinnedCalibrator().fit([
                {"confidence": 80, "won": "False"}
            ])

    def test_portfolio_session_rejects_naive_timestamp(self):
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            session_name(pd.Timestamp("2025-01-01").to_pydatetime())

    def test_broker_stop_level_uses_executable_entry(self):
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
                RiskConfig(min_rr=0.1),
                Path(folder) / "risk.json",
            )
            result = manager.build_plan(
                pattern(stop=99.0, target=100.5),
                symbol="XAUUSD",
                equity=10_000,
                spread=0.02,
                symbol_spec=spec,
            )
        self.assertFalse(result.approved)
        self.assertIn("broker minimum", result.reason)


if __name__ == "__main__":
    unittest.main()