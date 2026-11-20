import math
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from patterns import (
    Direction,
    Pattern,
    PatternType,
    detect_probability_score,
)
from signal_filter import SignalDedup, SignalFilter
from event_backtester import BacktestConfig, EventBacktester
from tick_replay import replay_trade
from trade_logic import evaluate_trade_logic


UTC = timezone.utc


def _pattern(
    direction=Direction.BULLISH,
    entry=100.0,
    stop=99.0,
    target=102.0,
    confidence=82.0,
):
    return Pattern(
        name="audit pattern",
        ptype=PatternType.CHART,
        direction=direction,
        confidence=confidence,
        timeframe="M5",
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
        entry=entry,
        stop_loss=stop,
        take_profit=target,
    )


def _history(rows=240):
    close = np.linspace(100.0, 120.0, rows)
    return pd.DataFrame(
        {
            "Open": close - 0.1,
            "High": close + 0.5,
            "Low": close - 0.5,
            "Close": close,
            "Volume": np.linspace(100, 200, rows),
        },
        index=pd.date_range("2025-01-01", periods=rows, freq="1h", tz="UTC"),
    )


class V254PreEnhancementTests(unittest.TestCase):
    def test_pattern_rr_rejects_wrong_side_and_neutral_geometry(self):
        self.assertEqual(_pattern(stop=101, target=99).rr, 0.0)
        self.assertEqual(_pattern(direction=Direction.NEUTRAL).rr, 0.0)
        self.assertEqual(
            _pattern(
                direction=Direction.BEARISH,
                stop=101,
                target=98,
            ).rr,
            2.0,
        )

    def test_dedup_respects_configured_window_and_normalizes_timezones(self):
        dedup = SignalDedup(5)
        pattern = _pattern()
        first = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
        dedup.register(pattern, first)
        self.assertTrue(dedup.is_duplicate(pattern, first + timedelta(minutes=4)))
        self.assertFalse(dedup.is_duplicate(pattern, first + timedelta(minutes=6)))
        with self.assertRaises(ValueError):
            SignalDedup(0)

    def test_filter_preserves_structural_levels_across_timeframes(self):
        pattern = _pattern(stop=99.25, target=102.75)
        filter_ = SignalFilter(
            min_confidence=0,
            min_grade="D",
            max_per_tf_per_side=1,
        )
        filtered, *_ = filter_.process(
            {"M5": [pattern]},
            {"H1": _history(), "H4": _history()},
            as_of=pattern.timestamp,
            apply_dedup=False,
        )
        self.assertEqual(filtered["M5"][0].stop_loss, 99.25)
        self.assertEqual(filtered["M5"][0].take_profit, 102.75)

    def test_trade_logic_blocks_invalid_cost_inputs(self):
        decision = evaluate_trade_logic(
            _pattern(),
            spread=0.1,
            slippage_per_side=math.nan,
            atr=2.0,
            calibrated_probability=0.7,
            calibration_samples=50,
        )
        self.assertEqual(decision.status, "BLOCKED")
        self.assertTrue(
            any("finite and nonnegative" in item for item in decision.blockers)
        )

    def test_trade_logic_handles_invalid_calibration_sample_without_crashing(self):
        decision = evaluate_trade_logic(
            _pattern(),
            spread=0.1,
            atr=2.0,
            calibrated_probability=0.7,
            calibration_samples=math.nan,
        )
        self.assertEqual(decision.status, "BLOCKED")
        self.assertIn(
            "Calibration sample count must be a nonnegative integer",
            decision.blockers,
        )

    def test_tick_replay_rejects_reversed_time_horizon(self):
        index = pd.date_range("2026-01-01", periods=2, freq="1s", tz="UTC")
        ticks = pd.DataFrame(
            {"bid": [99.9, 100.0], "ask": [100.1, 100.2]},
            index=index,
        )
        with self.assertRaisesRegex(ValueError, "must not precede"):
            replay_trade(
                ticks,
                side="BUY",
                entry_not_before=index[1],
                exit_not_after=index[0],
                stop_loss=99.0,
                take_profit=102.0,
            )

    def test_heuristic_output_is_not_labelled_win_probability(self):
        frame = _history(60)
        bullish = [_pattern(confidence=90) for _ in range(5)]
        names = {
            p.name for p in detect_probability_score(frame, "M5", bullish)
        }
        self.assertTrue(any(name.startswith("Directional Score:") for name in names))
        self.assertFalse(any("Win Probability" in name for name in names))

    def test_event_target_limit_is_not_worsened_by_exit_costs(self):
        index = pd.date_range("2026-01-01", periods=3, freq="5min", tz="UTC")
        buy_frame = pd.DataFrame(
            {
                "Open": [100.0, 100.0, 100.0],
                "High": [100.2, 100.2, 103.0],
                "Low": [99.8, 99.8, 99.8],
                "Close": [100.0, 100.0, 102.5],
            },
            index=index,
        )
        cfg = BacktestConfig(
            warmup_bars=2,
            max_hold_bars=1,
            spread=0.2,
            slippage=0.1,
            entry_level_mode="structural",
        )
        buy = EventBacktester(cfg).run(
            buy_frame, lambda _: [_pattern()]
        )[0]
        self.assertEqual(buy.exit_reason, "TARGET")
        self.assertEqual(buy.exit_price, 102.0)

        sell_frame = buy_frame.copy()
        sell_frame.iloc[-1] = [100.0, 100.2, 97.0, 97.5]
        sell = EventBacktester(cfg).run(
            sell_frame,
            lambda _: [
                _pattern(
                    direction=Direction.BEARISH,
                    stop=101.0,
                    target=98.0,
                )
            ],
        )[0]
        self.assertEqual(sell.exit_reason, "TARGET")
        self.assertEqual(sell.exit_price, 98.0)


if __name__ == "__main__":
    unittest.main()