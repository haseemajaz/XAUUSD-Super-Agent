import unittest

import numpy as np
import pandas as pd

from opportunity_radar import build_opportunity_radar, build_zones, state_change_events


def sample_frame(rows=240):
    index = pd.date_range("2026-01-01", periods=rows, freq="15min", tz="UTC")
    base = 2350 + np.sin(np.linspace(0, 16 * np.pi, rows)) * 7
    close = base + np.linspace(-1, 1, rows)
    opened = close - np.sin(np.linspace(0, 8 * np.pi, rows)) * 0.6
    high = np.maximum(opened, close) + 1.2
    low = np.minimum(opened, close) - 1.2
    volume = 100 + (np.arange(rows) % 20) * 4
    return pd.DataFrame(
        {"Open": opened, "High": high, "Low": low, "Close": close, "Volume": volume},
        index=index,
    )


class OpportunityRadarTests(unittest.TestCase):
    def test_clusters_levels_into_scored_zones(self):
        df = sample_frame()
        zones = build_zones(df, float(df["Close"].iloc[-1]))
        self.assertTrue(zones)
        self.assertTrue(all(0 <= zone.strength <= 100 for zone in zones))
        self.assertTrue(all(zone.low < zone.high for zone in zones))

    def test_returns_explainable_scenarios(self):
        df = sample_frame()
        current = float(df["High"].max() - 0.8)
        items = build_opportunity_radar(
            {"M15": df}, current, timeframes=("M15",)
        )
        self.assertTrue(items)
        item = items[0]
        self.assertIn(
            item["state"], {"WATCHING", "ARMED", "RETEST PENDING", "TRIGGERED"}
        )
        self.assertIn("ema100", item)
        self.assertIn("tick_volume", item)
        self.assertIn("score_components", item)
        self.assertIn("readiness", item)
        self.assertIn("multi_timeframe", item)
        self.assertIn("volatility", item)
        self.assertIn("why_now", item)
        self.assertIn(item["decision_grade"], {"A", "B", "C"})
        self.assertNotIn("%", item["breakout_likelihood"])

    def test_state_change_alerts_are_deduplicated(self):
        item = {
            "id": "M15:RESISTANCE:BREAKOUT_RETEST:LONG:2355",
            "state": "ARMED",
            "timeframe": "M15",
            "direction": "LONG",
            "thesis": "test",
        }
        current, events = state_change_events({}, [item], "12:00:00")
        self.assertEqual(len(events), 1)
        _, repeated = state_change_events(current, [item], "12:01:00")
        self.assertEqual(repeated, [])


if __name__ == "__main__":
    unittest.main()