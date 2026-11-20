from datetime import datetime, timezone
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

import database
from patterns import (
    _atr_at,
    _historical_winrate,
    detect_asian_range_fade,
    detect_candles,
    detect_killzones,
    detect_momentum_shift,
    detect_session_and_gold,
)


def _frame(index, close=105.0):
    values = np.full(len(index), close, dtype=float)
    return pd.DataFrame(
        {
            "Open": values - 0.2,
            "High": values + 1.0,
            "Low": values - 1.0,
            "Close": values + 0.2,
            "Volume": np.full(len(index), 100.0),
        },
        index=index,
    )


class V253DeepAuditTests(unittest.TestCase):
    def test_candle_detector_does_not_reissue_stale_patterns(self):
        index = pd.date_range("2026-01-01", periods=20, freq="5min", tz="UTC")
        frame = _frame(index)
        # A historical doji must not be attached to the latest price/time.
        frame.iloc[5, frame.columns.get_loc("Open")] = 100.0
        frame.iloc[5, frame.columns.get_loc("Close")] = 100.01
        frame.iloc[5, frame.columns.get_loc("High")] = 101.0
        frame.iloc[5, frame.columns.get_loc("Low")] = 99.0
        self.assertNotIn("Doji", {p.name for p in detect_candles(frame, "M5")})

    def test_session_logic_uses_historical_bar_time_not_host_clock(self):
        # 2024-01-01 was Monday and 08:00 UTC is the London window.
        index = pd.date_range(
            "2023-12-31 21:00", "2024-01-01 08:00", freq="15min", tz="UTC"
        )
        frame = _frame(index)
        names = {p.name for p in detect_session_and_gold(frame, "M15")}
        self.assertIn("London Open Session", names)
        self.assertIn("Day Profile: Monday", names)
        self.assertTrue(
            any(p.name.startswith("London KZ") for p in detect_killzones(frame, "M15"))
        )

    def test_asian_fade_uses_latest_actual_session_not_smallest_bars(self):
        index = pd.date_range(
            "2024-01-01 12:00", "2024-01-02 07:30", freq="15min", tz="UTC"
        )
        frame = _frame(index)
        # Extreme older bars must not contaminate the Jan 1/2 Asian range.
        old = frame.index < pd.Timestamp("2024-01-01 22:00", tz="UTC")
        frame.loc[old, "High"] = 200.0
        frame.loc[old, "Low"] = 50.0
        asian = (frame.index >= pd.Timestamp("2024-01-01 22:00", tz="UTC")) & (
            frame.index < pd.Timestamp("2024-01-02 07:00", tz="UTC")
        )
        frame.loc[asian, ["Open", "Close"]] = [105.0, 105.2]
        frame.loc[asian, "High"] = 110.0
        frame.loc[asian, "Low"] = 100.0
        frame.iloc[-1, frame.columns.get_loc("Open")] = 108.0
        frame.iloc[-1, frame.columns.get_loc("Close")] = 108.0
        frame.iloc[-1, frame.columns.get_loc("High")] = 114.0
        frame.iloc[-1, frame.columns.get_loc("Low")] = 107.0
        names = {p.name for p in detect_asian_range_fade(frame, "M15")}
        self.assertIn("Asian Range Fade — Judas Short @ $110.00", names)

    def test_bar_miss_falls_back_to_executable_ticks(self):
        class Feed:
            def get_ohlcv(self, timeframe, bars=100):
                index = pd.DatetimeIndex(
                    [pd.Timestamp.now(tz="UTC") - pd.Timedelta(seconds=5)]
                )
                return pd.DataFrame(
                    {"High": [100.5], "Low": [99.5], "Close": [100.0]},
                    index=index,
                )

        with tempfile.TemporaryDirectory() as folder:
            with patch.object(database, "DB_PATH", Path(folder) / "scanner.db"):
                database.init_db()
                sid = database.save_setup(
                    {
                        "name": "fallback",
                        "direction": "BUY",
                        "timeframe": "M5",
                        "entry": 100.0,
                        "sl": 99.0,
                        "tp": 101.0,
                        "rr": 1.0,
                        "confidence": 80.0,
                    }
                )
                conn = database.get_conn()
                fired = conn.execute(
                    "SELECT fired_ts FROM setups WHERE id=?", (sid,)
                ).fetchone()[0]
                conn.execute(
                    "INSERT INTO price_ticks (ts,price,bid,ask,observed_utc,time_basis) VALUES (?,?,?,?,?,?)",
                    (fired + 1, 101.1, 101.0, 101.2, datetime.fromtimestamp(fired+1, timezone.utc).isoformat(), "broker_observed"),
                )
                conn.commit()
                conn.close()
                with patch("database.time.time", return_value=fired+2):
                    database.resolve_pending_via_ticks(Feed())
                conn = database.get_conn()
                row = dict(
                    conn.execute("SELECT * FROM setups WHERE id=?", (sid,)).fetchone()
                )
                conn.close()
        self.assertEqual(row["outcome"], "win")
        self.assertEqual(row["resolution_method"], "sampled_bid_ask")

    def test_invalid_setups_and_crossed_ticks_are_rejected(self):
        invalid = {
            "name": "invalid",
            "direction": "BUY",
            "timeframe": "M5",
            "entry": 100.0,
            "sl": 101.0,
            "tp": 99.0,
            "rr": 1.0,
            "confidence": 80.0,
        }
        with self.assertRaises(ValueError):
            database.save_setup(invalid)
        with self.assertRaises(ValueError):
            database.save_tick(100.0, bid=101.0, ask=100.0)

    def test_sparse_embedded_history_is_not_reported_as_fifty_percent(self):
        index = pd.date_range("2026-01-01", periods=40, freq="5min", tz="UTC")
        frame = _frame(index)

        def never_matches(O, H, L, C, i):
            return False, 0, 0, 0

        win_rate, support = _historical_winrate(
            never_matches, frame, len(frame)
        )
        self.assertIsNone(win_rate)
        self.assertEqual(support, 0)

    def test_historical_atr_does_not_use_future_extreme(self):
        high = np.full(30, 101.0)
        low = np.full(30, 99.0)
        close = np.full(30, 100.0)
        baseline = _atr_at(high, low, close, 15)
        high[20:] = 1000.0
        low[20:] = 1.0
        self.assertEqual(_atr_at(high, low, close, 15), baseline)

    def test_momentum_shift_reports_the_correct_prior_direction_count(self):
        index = pd.date_range("2026-01-01", periods=30, freq="5min", tz="UTC")
        frame = _frame(index, close=100.0)
        # Nine bullish bars followed by one large bearish engulf.
        for i in range(20, 29):
            frame.iloc[i, frame.columns.get_loc("Open")] = 100.0
            frame.iloc[i, frame.columns.get_loc("Close")] = 101.0
            frame.iloc[i, frame.columns.get_loc("High")] = 101.2
            frame.iloc[i, frame.columns.get_loc("Low")] = 99.8
        frame.iloc[-1, frame.columns.get_loc("Open")] = 101.2
        frame.iloc[-1, frame.columns.get_loc("Close")] = 99.5
        frame.iloc[-1, frame.columns.get_loc("High")] = 101.4
        frame.iloc[-1, frame.columns.get_loc("Low")] = 99.3
        names = {p.name for p in detect_momentum_shift(frame, "M5")}
        self.assertTrue(
            any(
                name.startswith("Momentum Shift — Bearish Exhaustion (9/10")
                for name in names
            )
        )


if __name__ == "__main__":
    unittest.main()