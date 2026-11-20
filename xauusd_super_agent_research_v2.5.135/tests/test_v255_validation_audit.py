import json
import math
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from calibration import BinnedCalibrator, HierarchicalBinnedCalibrator
from data_manager import assert_usable, inspect_quality, load_snapshot, write_snapshot
from risk_manager import RiskConfig, RiskManager
from walk_forward import chronological_folds, run_walk_forward
from event_backtester import BacktestConfig, EventBacktester


def _frame(rows=5):
    close = np.linspace(100, 101, rows)
    return pd.DataFrame(
        {
            "Open": close,
            "High": close + 0.5,
            "Low": close - 0.5,
            "Close": close,
        },
        index=pd.date_range("2026-01-01", periods=rows, freq="5min", tz="UTC"),
    )


def _pattern(entry=100.0, stop=99.0, target=102.0):
    return SimpleNamespace(
        entry=entry,
        stop_loss=stop,
        take_profit=target,
        rr=abs(target - entry) / abs(entry - stop),
        signal="BUY",
        _grade="A",
    )


def _spec(**updates):
    values = {
        "trade_tick_size": 0.01,
        "trade_tick_value": 1.0,
        "volume_min": 0.01,
        "volume_max": 100.0,
        "volume_step": 0.01,
        "point": 0.01,
        "trade_stops_level": 0,
        "volume_limit": 0,
    }
    values.update(updates)
    return values


class V255ValidationAuditTests(unittest.TestCase):
    def test_calibrator_rejects_nonfinite_prediction_and_out_of_range_fit(self):
        model = BinnedCalibrator().fit(
            [{"confidence": 80, "won": True}]
        )
        with self.assertRaises(ValueError):
            model.predict(math.nan)
        with self.assertRaises(ValueError):
            BinnedCalibrator().fit(
                [{"confidence": 1000, "won": True}]
            )
        with self.assertRaises(ValueError):
            HierarchicalBinnedCalibrator(min_group_samples=0)

    def test_data_quality_detects_nan_and_assertion_blocks_it(self):
        frame = _frame()
        frame.iloc[2, frame.columns.get_loc("Close")] = math.nan
        quality = inspect_quality(frame, "M5")
        self.assertEqual(quality.nonfinite_prices, 1)
        with self.assertRaisesRegex(ValueError, "nonfinite"):
            assert_usable(quality)
        empty = inspect_quality(_frame().iloc[0:0], "M5")
        with self.assertRaisesRegex(ValueError, "empty"):
            assert_usable(empty)

    def test_snapshot_loader_rejects_timeframe_mismatch_and_path_escape(self):
        with tempfile.TemporaryDirectory() as folder:
            write_snapshot(_frame(), "M5", folder)
            manifest_path = Path(folder) / "M5.manifest.json"
            manifest = json.loads(manifest_path.read_text())
            manifest["timeframe"] = "H1"
            manifest_path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "timeframe"):
                load_snapshot(folder, "M5")

            manifest["timeframe"] = "M5"
            manifest["file"] = "../outside.csv"
            manifest_path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "unsafe"):
                load_snapshot(folder, "M5")

    def test_fold_builder_rejects_fractional_and_boolean_sizes(self):
        with self.assertRaises(ValueError):
            list(chronological_folds(100.5, 50, 20))
        with self.assertRaises(ValueError):
            list(chronological_folds(100, 50, 20, step_bars=True))

    def test_walk_forward_rejects_invalid_candidates_and_trial_count(self):
        config = BacktestConfig(warmup_bars=2)
        with self.assertRaises(ValueError):
            run_walk_forward(
                _frame(20),
                lambda _: [],
                config,
                confidence_candidates=(70, math.nan),
                train_bars=10,
                test_bars=5,
            )
        with self.assertRaises(ValueError):
            run_walk_forward(
                _frame(20),
                lambda _: [],
                config,
                confidence_candidates=(70,),
                train_bars=10,
                test_bars=5,
                declared_trials=0,
            )

    def test_event_backtester_rejects_fractional_and_nan_configuration(self):
        with self.assertRaises(ValueError):
            EventBacktester(
                BacktestConfig(warmup_bars=2.5)
            ).run(_frame(), lambda _: [])
        with self.assertRaises(ValueError):
            EventBacktester(
                BacktestConfig(warmup_bars=2, min_confidence=math.nan)
            ).run(_frame(), lambda _: [])

    def test_risk_configuration_is_validated_at_construction(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                RiskManager(
                    RiskConfig(risk_pct=math.nan),
                    Path(folder) / "risk.json",
                )
            with self.assertRaises(ValueError):
                RiskManager(
                    RiskConfig(allowed_grades=()),
                    Path(folder) / "risk.json",
                )

    def test_auxiliary_broker_spec_cannot_bypass_validation(self):
        with tempfile.TemporaryDirectory() as folder:
            manager = RiskManager(
                RiskConfig(min_rr=1.0),
                Path(folder) / "risk.json",
            )
            plan = manager.build_plan(
                _pattern(),
                symbol="XAUUSD",
                equity=10_000,
                spread=0.02,
                symbol_spec=_spec(point=math.nan),
            )
        self.assertFalse(plan.approved)
        self.assertIn("broker point", plan.reason)

    def test_spread_cannot_move_executable_entry_beyond_target(self):
        with tempfile.TemporaryDirectory() as folder:
            manager = RiskManager(
                RiskConfig(
                    min_rr=0.1,
                    max_spread_price=1.0,
                    max_spread_to_stop=1.0,
                ),
                Path(folder) / "risk.json",
            )
            plan = manager.build_plan(
                _pattern(target=100.2),
                symbol="XAUUSD",
                equity=10_000,
                spread=0.5,
                symbol_spec=_spec(),
            )
        self.assertFalse(plan.approved)
        self.assertIn("geometry", plan.reason)

if __name__ == "__main__":
    unittest.main()