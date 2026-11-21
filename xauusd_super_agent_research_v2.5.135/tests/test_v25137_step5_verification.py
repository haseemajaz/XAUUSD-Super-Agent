"""v2.5.137 Step 5 — verification depth regressions.

- patterns is a package split by detector family with the full
  original public surface re-exported;
- scan_all still runs end-to-end on a synthetic frame;
- the test INDEX documents the bounded consolidation status.
"""
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

import patterns

ROOT = Path(__file__).resolve().parents[1]
FAMILIES = ["core", "candles", "smc", "chart", "sr", "indicators",
            "bill_williams", "volume", "session", "context_detectors",
            "confluence", "strategies"]


def _frame(n=300):
    np.random.seed(7)
    idx = pd.date_range("2026-11-18", periods=n, freq="5min", tz="UTC")
    o = 2000 + np.cumsum(np.random.randn(n) * 0.7)
    c = o + np.random.randn(n) * 0.5
    h = np.maximum(o, c) + np.abs(np.random.randn(n)) * 0.4
    lo = np.minimum(o, c) - np.abs(np.random.randn(n)) * 0.4
    return pd.DataFrame({"time": idx, "Open": o, "High": h, "Low": lo,
                         "Close": c, "Volume": np.random.randint(50, 500, n),
                         "Spread": 20}, index=idx)


class PatternsPackageTests(unittest.TestCase):
    def test_families_exist(self):
        for fam in FAMILIES:
            self.assertTrue((ROOT / "patterns" / f"{fam}.py").is_file(), fam)
        self.assertFalse((ROOT / "patterns.py").exists())

    def test_public_surface_reexported(self):
        for name in ("scan_all", "detect_candles", "detect_smc", "detect_sr",
                     "detect_indicators", "detect_volume", "detect_killzones",
                     "detect_htf_bias", "detect_fibonacci", "detect_sr_flip",
                     "build_market_context", "compute_confluence",
                     "Pattern", "PatternType", "Direction", "_atr",
                     "adx_components", "signed_ema_series"):
            self.assertTrue(hasattr(patterns, name), name)
            self.assertIn(name, patterns.__all__)

    def test_scan_all_runs(self):
        out = patterns.scan_all(_frame(), "M5")
        self.assertIsInstance(out, list)
        self.assertGreater(len(out), 0)


class ConsolidationDocTests(unittest.TestCase):
    def test_index_documents_bounded_consolidation(self):
        index = (ROOT / "tests" / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn("Consolidation status (v2.5.137 Step 5b", index)
        self.assertIn("scope_builder.py", index)


if __name__ == "__main__":
    unittest.main()
