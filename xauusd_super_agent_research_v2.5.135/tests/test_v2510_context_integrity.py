import math
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from gold_intelligence import GoldContext, build_gold_intelligence, load_gold_context
from market_context import (
    evaluate_readiness,
    multi_timeframe_context,
    volatility_context,
)
from patterns import Direction, PatternType, _make
from playbook_strategies import _pattern
from signal_filter import adjust_sl_tp


def market_frame(rows=100):
    close = 2300 + np.linspace(0, 20, rows)
    return pd.DataFrame(
        {
            "Open": close - 0.2,
            "High": close + 1,
            "Low": close - 1,
            "Close": close,
        }
    )


class ContextIntegrityTests(unittest.TestCase):
    def test_invalid_cost_inputs_cannot_become_release_candidate(self):
        opportunity = {"state": "TRIGGERED", "score": 90, "estimated_rr": 2}
        context = {
            "session": {"quality": "GOOD"},
            "volatility": {"regime": "NORMAL"},
            "mtf": {"label": "ALIGNED"},
        }
        for spread, atr in ((-0.1, 2), (math.nan, 2), (0.1, 0), (0.1, math.inf)):
            result = evaluate_readiness(
                opportunity, spread=spread, atr=atr, **context
            )
            self.assertEqual(result["status"], "BLOCKED")
            self.assertIn("Invalid spread or ATR input", result["blockers"])
            self.assertIsNone(result["spread_atr"])

    def test_missing_context_cannot_become_release_candidate(self):
        result = evaluate_readiness(
            {"state": "TRIGGERED", "score": 90, "estimated_rr": 2},
            spread=0.1,
            atr=2,
        )
        self.assertEqual(result["status"], "WAIT")
        self.assertFalse(result["passed"])
        self.assertIn("Session context unavailable", result["blockers"])
        self.assertIn("Volatility context unavailable", result["blockers"])
        self.assertIn("Higher-timeframe context unavailable", result["blockers"])

    def test_empty_mtf_evidence_is_unknown(self):
        result = multi_timeframe_context({}, "LONG")
        self.assertEqual(result["label"], "UNKNOWN")
        self.assertEqual(result["available_count"], 0)

    def test_invalid_direction_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "LONG or SHORT"):
            multi_timeframe_context({"H1": market_frame()}, "SIDEWAYS")

    def test_malformed_ohlc_is_rejected(self):
        frame = market_frame()
        frame.loc[10, "High"] = frame.loc[10, "Low"] - 1
        with self.assertRaisesRegex(ValueError, "High"):
            volatility_context(frame)

    def test_nonfinite_technical_close_is_rejected(self):
        frame = market_frame()
        frame.loc[70, "Close"] = np.nan
        with self.assertRaisesRegex(ValueError, "finite positive"):
            build_gold_intelligence({"H1": frame})

    def test_invalid_direct_gold_context_is_rejected(self):
        context = GoldContext(
            time_utc=datetime(2026, 1, 5, tzinfo=timezone.utc),
            dxy_gold_corr_60d=1.2,
        )
        with self.assertRaisesRegex(ValueError, "valid range"):
            build_gold_intelligence({"H1": market_frame()}, context)

    def test_loader_sanitizes_out_of_range_observations(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "gold.csv"
            path.write_text(
                "time_utc,futures_volume_ratio,cot_managed_money_percentile,"
                "options_iv_rank_pct,put_call_oi_ratio,dxy_gold_corr_60d\n"
                "2026-01-05T11:00:00Z,-2,101,-1,-0.5,1.5\n",
                encoding="utf-8",
            )
            context = load_gold_context(
                path,
                as_of=datetime(2026, 1, 5, 12, tzinfo=timezone.utc),
                max_age_hours=4,
            )
            self.assertIsNone(context.futures_volume_ratio)
            self.assertIsNone(context.cot_managed_money_percentile)
            self.assertIsNone(context.options_iv_rank_pct)
            self.assertIsNone(context.put_call_oi_ratio)
            self.assertIsNone(context.dxy_gold_corr_60d)

    def test_invalid_max_age_is_rejected(self):
        for value in (0, -1, math.nan, math.inf):
            with self.assertRaisesRegex(ValueError, "positive finite"):
                load_gold_context("missing.csv", max_age_hours=value)

    def test_server_does_not_round_signal_prices_to_two_decimals(self):
        source = Path(__file__).resolve().parents[1].joinpath("server.py").read_text(
            encoding="utf-8"
        )
        self.assertIn('"entry":      float(p.entry)', source)
        self.assertNotIn("round(p.entry,      2)", source)

    def test_pattern_constructors_preserve_source_precision(self):
        timestamp = datetime(2026, 1, 5, tzinfo=timezone.utc)
        pattern = _make(
            2300.12345,
            0.45678,
            Direction.BULLISH,
            80,
            "H1",
            timestamp,
            PatternType.CHART,
            "precision",
        )
        self.assertEqual(pattern.entry, 2300.12345)
        self.assertAlmostEqual(pattern.stop_loss, 2299.43828)
        playbook = _pattern(
            "precision",
            PatternType.CHART,
            Direction.BULLISH,
            80,
            "H1",
            timestamp,
            2300.12345,
            2299.98765,
            2301.54321,
            "test",
        )
        self.assertEqual(playbook.entry, 2300.12345)
        self.assertEqual(playbook.stop_loss, 2299.98765)
        self.assertEqual(playbook.take_profit, 2301.54321)

    def test_dynamic_levels_preserve_precision(self):
        timestamp = datetime(2026, 1, 5, tzinfo=timezone.utc)
        pattern = _pattern(
            "precision",
            PatternType.CHART,
            Direction.BULLISH,
            80,
            "H1",
            timestamp,
            2300.12345,
            2299,
            2302,
            "test",
        )
        stop, target = adjust_sl_tp(
            pattern, {"atr": 0.12345, "sl_mult": 1.5, "tp_mult": 3}
        )
        self.assertAlmostEqual(stop, 2299.938275)
        self.assertAlmostEqual(target, 2300.4938)


if __name__ == "__main__":
    unittest.main()