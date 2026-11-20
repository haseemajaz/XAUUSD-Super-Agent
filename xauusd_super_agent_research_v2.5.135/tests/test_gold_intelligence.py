import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from gold_intelligence import (
    GoldContext, build_gold_intelligence, load_gold_context
)


def frame(rows=180, up=True):
    close = 2300 + (1 if up else -1) * np.linspace(0, 40, rows)
    return pd.DataFrame({
        "Open": close - 0.2, "High": close + 1, "Low": close - 1,
        "Close": close, "Volume": np.linspace(100, 150, rows),
    })


class GoldIntelligenceTests(unittest.TestCase):
    def test_missing_context_never_blocks_technical_packet(self):
        packet = build_gold_intelligence({"H1": frame(), "H4": frame()})
        self.assertEqual(packet.bias, "BULLISH")
        self.assertIn("gold_context", packet.missing_inputs)

    def test_loader_rejects_future_and_uses_latest_past_row(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "gold.csv"
            path.write_text(
                "time_utc,dxy_change_pct,real_yield_change_bps,source\n"
                "2026-01-05T11:00:00Z,-0.2,-2,verified\n"
                "2026-01-05T13:00:00Z,0.8,8,future\n",
                encoding="utf-8",
            )
            value = load_gold_context(
                path,
                as_of=datetime(2026, 1, 5, 12, tzinfo=timezone.utc),
                max_age_hours=4,
            )
            self.assertAlmostEqual(value.dxy_change_pct, -0.2)

    def test_stale_context_is_disabled(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "gold.csv"
            path.write_text(
                "time_utc,dxy_change_pct,source\n"
                "2026-01-01T00:00:00Z,-0.2,old\n",
                encoding="utf-8",
            )
            value = load_gold_context(
                path,
                as_of=datetime(2026, 1, 5, tzinfo=timezone.utc),
                max_age_hours=24,
            )
            self.assertIsNone(value)

    def test_macro_direction_requires_observed_rolling_relationship(self):
        context = GoldContext(
            time_utc=datetime(2026, 1, 5, tzinfo=timezone.utc),
            dxy_change_pct=1.0,
            real_yield_change_bps=5.0,
        )
        packet = build_gold_intelligence({"H1": frame()}, context, as_of=context.time_utc)
        self.assertIsNone(packet.macro_score)
        self.assertIn("dxy_gold_corr_60d_material", packet.missing_inputs)
        self.assertIn(
            "real_yield_gold_corr_60d_material", packet.missing_inputs
        )

    def test_macro_direction_uses_supplied_correlation_sign(self):
        context = GoldContext(
            time_utc=datetime(2026, 1, 5, tzinfo=timezone.utc),
            dxy_change_pct=1.0,
            dxy_gold_corr_60d=-0.6,
        )
        packet = build_gold_intelligence({"H1": frame()}, context, as_of=context.time_utc)
        self.assertLess(packet.macro_score, 0)


if __name__ == "__main__":
    unittest.main()