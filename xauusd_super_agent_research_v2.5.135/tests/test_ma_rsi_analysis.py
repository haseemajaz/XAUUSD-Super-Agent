import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from ma_rsi_analysis import (
    _rsi, analyze_timeframe, build_ma_rsi_analysis, save_ma_rsi,
)


def trend_frame(direction=1):
    count=260
    index=pd.date_range("2026-01-01",periods=count,freq="1h",tz="UTC")
    x=np.arange(count)
    close=90000+direction*x*55+np.sin(x/6)*320
    open_=close-direction*25
    return pd.DataFrame({
        "Open":open_,"High":np.maximum(open_,close)+120,
        "Low":np.minimum(open_,close)-120,"Close":close,
        "Volume":1200+x*2,
    },index=index)


class MARSITests(unittest.TestCase):
    def test_flat_market_rsi_is_neutral(self):
        close = pd.Series([2000.0] * 80)
        value = _rsi(close, 14)
        self.assertEqual(float(value.iloc[-1]), 50.0)

    def test_rsi_is_bounded(self):
        values=_rsi(trend_frame()["Close"],14)
        self.assertTrue(((values>=0)&(values<=100)).all())

    def test_bullish_trend_has_ma_and_rsi_packet(self):
        row=analyze_timeframe(trend_frame(1),"H1")
        self.assertIn(row["moving_averages"]["state"],{
            "BULLISH_STACK","BEARISH_STACK","COMPRESSED","MIXED"
        })
        self.assertIn("ema_200",row["moving_averages"]["values"])
        self.assertIn("ema_8_21",row["moving_averages"]["crosses"])
        self.assertIn("rsi_14",row["rsi"])
        self.assertIn(row["rsi"]["regime"],{"BULL_RANGE","BEAR_RANGE","RANGE"})
        self.assertIn("divergences",row["rsi"])
        self.assertIn("adaptive",row["moving_averages"])
        for key in ("hma_21","hma_55","vwma_20","kama_10",
                    "trend_efficiency","price_vwma_distance_atr"):
            self.assertIn(key,row["moving_averages"]["adaptive"])
        for key in ("percentile_100","zscore_100","momentum_phase"):
            self.assertIn(key,row["rsi"])

    def test_adaptive_ma_values_are_finite(self):
        row=analyze_timeframe(trend_frame(1),"H1")
        adaptive=row["moving_averages"]["adaptive"]
        self.assertTrue(np.isfinite(adaptive["hma_21"]))
        self.assertTrue(np.isfinite(adaptive["vwma_20"]))
        self.assertGreaterEqual(adaptive["trend_efficiency"],0)
        self.assertLessEqual(adaptive["trend_efficiency"],1)

    def test_zero_volume_vwma_falls_back_without_nan(self):
        df=trend_frame(1)
        df["Volume"]=0.0
        row=analyze_timeframe(df,"H1")
        adaptive=row["moving_averages"]["adaptive"]
        self.assertTrue(np.isfinite(adaptive["vwma_20"]))
        self.assertTrue(np.isfinite(adaptive["price_vwma_distance_atr"]))

    def test_packet_summary_and_atomic_save(self):
        packet=build_ma_rsi_analysis({
            "M15":trend_frame(1),"H1":trend_frame(-1),"D1":trend_frame(1)
        })
        self.assertEqual(packet.summary["timeframes_analyzed"],3)
        self.assertIn(packet.mtf_momentum["bias"],{"BULLISH","BEARISH","MIXED"})
        for key in ("bullish_stacks","bearish_stacks","compressed_ribbons",
                    "active_divergences","ma_rsi_conflicts",
                    "adaptive_bullish","adaptive_bearish","squeeze_releases"):
            self.assertIn(key,packet.summary)
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"ma_rsi.json"
            save_ma_rsi(packet,path)
            self.assertIn('"mtf_momentum"',path.read_text())


if __name__=="__main__":
    unittest.main()