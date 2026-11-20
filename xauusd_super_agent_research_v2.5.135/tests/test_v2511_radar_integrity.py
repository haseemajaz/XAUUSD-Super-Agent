import math
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from candle_matrix import analyze_timeframe, build_candle_matrix, candle_gate
from opportunity_radar import (
    Zone,
    _ema_context,
    _scenario,
    _volume_context,
    build_opportunity_radar,
    state_change_events,
)
from trade_radar import _candidate, _enrich_candidate, scan_trade_radar


def frame(rows=140):
    index = pd.date_range(
        "2026-10-01", periods=rows, freq="15min", tz="UTC"
    )
    close = 2300 + np.linspace(0, 20, rows)
    return pd.DataFrame(
        {
            "Open": close - 0.05,
            "High": close + 1,
            "Low": close - 1,
            "Close": close,
            "Volume": np.linspace(100, 150, rows),
        },
        index=index,
    )


class RadarIntegrityTests(unittest.TestCase):
    def test_candidate_preserves_precision_and_uses_directional_reward(self):
        row = _candidate(
            "H1",
            "TEST",
            "BUY",
            80,
            2300.12345,
            2299.98765,
            2300.10001,
            2300.11111,
            {},
            [],
            [],
        )
        self.assertEqual(row["trigger"], 2300.12345)
        self.assertEqual(row["invalidation"], 2299.98765)
        self.assertIn(
            "Structural target is not beyond the activation trigger",
            row["blockers"],
        )
        enriched = _enrich_candidate(row, frame())
        self.assertEqual(enriched["risk_reward_target1"], 0)
        self.assertEqual(enriched["workflow_stage"], "BLOCKED")

    def test_candidate_rejects_invalid_numbers_and_side(self):
        arguments = (
            "H1", "TEST", "BUY", 80, 2301, 2300, 2303, 2301, {}, [], []
        )
        with self.assertRaisesRegex(ValueError, "BUY or SELL"):
            _candidate(*arguments[:2], "SIDEWAYS", *arguments[3:])
        for position, value in ((4, math.nan), (5, -1), (6, math.inf)):
            changed = list(arguments)
            changed[position] = value
            with self.assertRaises(ValueError):
                _candidate(*changed)

    def test_candidate_blockers_do_not_leak_between_setups(self):
        data = frame()
        # Preserve an upward EMA structure but compress the recent range so
        # both breakout directions are represented.
        centre = float(data["Close"].iloc[-21])
        data.loc[data.index[-20:], "Close"] = centre
        data.loc[data.index[-20:], "Open"] = centre - 0.05
        data.loc[data.index[-20:], "High"] = centre + 1
        data.loc[data.index[-20:], "Low"] = centre - 1
        matrix = SimpleNamespace(
            coverage_pct=100,
            consensus_score=0,
            consensus_bias="NEUTRAL",
            required_timeframes=["H1"],
            frames={"H1": {"bias": "BEARISH", "score": -30}},
        )
        radar = scan_trade_radar({"H1": data}, matrix)
        ema_buy = next(
            row for row in radar.candidates
            if row["setup"] == "EMA20 TREND PULLBACK"
            and row["direction"] == "BUY"
        )
        sell_breakdown = next(
            row for row in radar.candidates
            if row["setup"] == "20-BAR BREAKDOWN WATCH"
        )
        self.assertIn("H1 candle structure is bearish", ema_buy["blockers"])
        self.assertNotIn(
            "H1 candle structure is bearish", sell_breakdown["blockers"]
        )

    def test_candle_matrix_rejects_bad_time_and_prices(self):
        naive = frame()
        naive.index = naive.index.tz_localize(None)
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            analyze_timeframe(naive, "H1")
        corrupt = frame()
        corrupt.loc[corrupt.index[10], "High"] = (
            corrupt.loc[corrupt.index[10], "Low"] - 1
        )
        with self.assertRaisesRegex(ValueError, "OHLC"):
            analyze_timeframe(corrupt, "H1")
        nonfinite = frame()
        nonfinite.loc[nonfinite.index[10], "Close"] = np.nan
        with self.assertRaisesRegex(ValueError, "finite and positive"):
            analyze_timeframe(nonfinite, "H1")

    def test_candle_matrix_rejects_duplicate_requirements(self):
        with self.assertRaisesRegex(ValueError, "duplicates"):
            build_candle_matrix({"H1": frame()}, ["H1", "H1"])

    def test_candle_gate_rejects_unknown_direction(self):
        matrix = build_candle_matrix({"H1": frame()}, ["H1"])
        with self.assertRaisesRegex(ValueError, "side must be"):
            candle_gate(matrix, "SIDEWAYS", "H1")

    def test_radar_rejects_invalid_candidate_limit(self):
        matrix = build_candle_matrix({"H1": frame()}, ["H1"])
        for value in (0, -1, 1.5, True):
            with self.assertRaisesRegex(ValueError, "positive integer"):
                scan_trade_radar({"H1": frame()}, matrix, max_candidates=value)

    def test_server_preserves_lifecycle_market_price_precision(self):
        source = Path(__file__).resolve().parents[1].joinpath("server.py").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            'signal["market_price"] = float(market_price)',
            source,
        )

    def test_breakout_never_uses_opposing_zone_behind_entry_as_target(self):
        data = frame()
        current = float(data["Close"].iloc[-1])
        atr = 2.0
        resistance = Zone(
            current - 0.2,
            current + 0.2,
            current,
            "RESISTANCE",
            80,
            2,
            3,
            True,
            ["test"],
        )
        support_behind_long = Zone(
            current - 12,
            current - 11,
            current - 11.5,
            "SUPPORT",
            80,
            2,
            3,
            True,
            ["test"],
        )
        item = _scenario(
            data,
            "H1",
            current,
            atr,
            resistance,
            "BREAKOUT_RETEST",
            "LONG",
            _ema_context(data, current, atr),
            _volume_context(data),
            support_behind_long,
        )
        midpoint = sum(item["entry_zone"]) / 2
        self.assertGreater(item["target"], midpoint)
        self.assertGreaterEqual(item["estimated_rr"], 1.5)

    def test_opportunity_radar_rejects_invalid_controls(self):
        data = frame()
        current = float(data["Close"].iloc[-1])
        for limit in (0, -1, 1.5, True):
            with self.assertRaisesRegex(ValueError, "positive integer"):
                build_opportunity_radar(
                    {"H1": data}, current, timeframes=("H1",), limit=limit
                )
        with self.assertRaisesRegex(ValueError, "unique timeframe"):
            build_opportunity_radar(
                {"H1": data}, current, timeframes=("H1", "H1")
            )
        for price in (0, -1, math.nan, math.inf):
            with self.assertRaisesRegex(ValueError, "finite and positive"):
                build_opportunity_radar(
                    {"H1": data}, price, timeframes=("H1",)
                )

    def test_rank_disappearance_is_not_reported_as_invalidation(self):
        _, events = state_change_events(
            {"scenario-1": "ARMED"}, [], "2026-01-05T12:00:00Z"
        )
        self.assertEqual(events[0]["to"], "NO_LONGER_RANKED")
        self.assertNotIn("INVALIDATED", events[0]["to"])


if __name__ == "__main__":
    unittest.main()