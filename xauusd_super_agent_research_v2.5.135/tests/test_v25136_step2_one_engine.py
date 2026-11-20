"""v2.5.136 Step 2 regression tests: one shared scan engine.

Both entry points must use scan_engine for the shared cycle stages,
and the engine must preserve the research-only boundary.
"""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestSharedEngineAdoption(unittest.TestCase):
    def test_engine_module_exists_and_is_research_only(self):
        source = (ROOT / "scan_engine.py").read_text(encoding="utf-8")
        self.assertIn("def build_research_packets", source)
        self.assertIn("def fetch_frames", source)
        self.assertIn("def build_shared_export_snapshot", source)
        self.assertNotIn("order_send", source)
        self.assertNotIn("execution_enabled", source)

    def test_server_loop_uses_engine(self):
        source = (ROOT / "server.py").read_text(encoding="utf-8")
        self.assertIn("from scan_engine import", source)
        self.assertIn("build_research_packets(", source)
        self.assertIn("fetch_frames(", source)
        # The server no longer builds the shared packets itself.
        self.assertNotIn("build_candle_matrix(chart_data, TIMEFRAMES)", source)
        self.assertNotIn("scan_trade_radar(\n                    chart_data", source)

    def test_scanner_loop_uses_engine(self):
        source = (ROOT / "scanner.py").read_text(encoding="utf-8")
        self.assertIn("from scan_engine import", source)
        self.assertIn("build_research_packets(", source)
        self.assertIn("fetch_frames(", source)
        self.assertNotIn("build_candle_matrix(\n                    all_candle_frames", source)


class TestEngineBehaviour(unittest.TestCase):
    def test_fetch_frames_filters_short_frames_and_warns(self):
        import pandas as pd
        import scan_engine

        def frame(n, freq):
            idx = pd.date_range(end="2026-01-01 05:00", periods=n,
                                freq=freq, tz="UTC")
            return pd.DataFrame(
                {"Open": 1.0, "High": 1.0, "Low": 1.0, "Close": 1.0,
                 "Volume": 1.0}, index=idx)

        class FakeFeed:
            def get_ohlcv(self, tf, bars=0):
                return frame(60, "5min") if tf == "M5" else frame(10, "1h")

        warned = []
        frames = scan_engine.fetch_frames(
            FakeFeed(), ["M5", "H1"], bars=100, min_bars=50,
            as_of=pd.Timestamp("2026-01-01 05:05", tz="UTC"),
            warn=lambda tf, df: warned.append(tf))
        self.assertEqual(sorted(frames), ["M5"])
        self.assertEqual(warned, ["H1"])

    def test_packets_dataclass_shape(self):
        import scan_engine
        names = [f.name for f in scan_engine.ResearchPackets.__dataclass_fields__.values()]
        for expected in ("candle_matrix", "fib_fvg", "smc_price_action",
                         "ma_rsi", "gold_intelligence", "tracker_snapshot",
                         "fib_research_report", "radar"):
            self.assertIn(expected, names)


if __name__ == "__main__":
    unittest.main()
