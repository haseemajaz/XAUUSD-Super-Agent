import unittest
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from market_context import (
    evaluate_readiness,
    multi_timeframe_context,
    session_context,
    volatility_context,
)


def trending_frame(rows=160, direction=1, volatility=1.0):
    close = 2300 + direction * np.linspace(0, 30, rows)
    wave = np.sin(np.linspace(0, 8, rows)) * volatility
    close = close + wave
    return pd.DataFrame(
        {
            "Open": close - direction * 0.2,
            "High": close + volatility,
            "Low": close - volatility,
            "Close": close,
            "Volume": np.linspace(100, 160, rows),
        },
        index=pd.date_range("2026-01-01", periods=rows, freq="15min"),
    )


class MarketContextTests(unittest.TestCase):
    def test_overlap_session_is_high_quality(self):
        ctx = session_context(datetime(2026, 1, 5, 13, tzinfo=timezone.utc))
        self.assertEqual(ctx["name"], "LONDON/NEW YORK OVERLAP")
        self.assertEqual(ctx["quality"], "HIGH")

    def test_rollover_is_avoid(self):
        ctx = session_context(datetime(2026, 1, 5, 22, tzinfo=timezone.utc))
        self.assertEqual(ctx["quality"], "AVOID")

    def test_sessions_are_dst_aware(self):
        ctx = session_context(
            datetime(2026, 3, 20, 12, 30, tzinfo=timezone.utc)
        )
        self.assertEqual(ctx["name"], "LONDON/NEW YORK OVERLAP")

    def test_volatility_context_is_bounded(self):
        ctx = volatility_context(trending_frame())
        self.assertIn(ctx["regime"], {"COMPRESSED", "NORMAL", "EXPANDING", "EXTREME"})
        self.assertGreaterEqual(ctx["percentile"], 0)
        self.assertLessEqual(ctx["percentile"], 100)

    def test_multi_timeframe_alignment(self):
        frames = {tf: trending_frame() for tf in ("M5", "M15", "H1")}
        ctx = multi_timeframe_context(frames, "LONG")
        self.assertEqual(ctx["label"], "ALIGNED")
        self.assertEqual(ctx["aligned_count"], 3)

    def test_readiness_release_candidate(self):
        item = {"state": "TRIGGERED", "score": 82, "estimated_rr": 2.0}
        result = evaluate_readiness(
            item,
            spread=0.15,
            atr=2.0,
            session={"quality": "GOOD"},
            volatility={"regime": "NORMAL"},
            mtf={"label": "ALIGNED"},
        )
        self.assertEqual(result["status"], "RELEASE CANDIDATE")
        self.assertTrue(result["passed"])

    def test_readiness_exposes_blockers(self):
        item = {"state": "WATCHING", "score": 60, "estimated_rr": 1.2}
        result = evaluate_readiness(
            item,
            spread=0.5,
            atr=2.0,
            session={"quality": "AVOID"},
            volatility={"regime": "EXTREME"},
            mtf={"label": "CONFLICTING"},
        )
        self.assertEqual(result["status"], "BLOCKED")
        self.assertGreaterEqual(len(result["blockers"]), 5)


if __name__ == "__main__":
    unittest.main()