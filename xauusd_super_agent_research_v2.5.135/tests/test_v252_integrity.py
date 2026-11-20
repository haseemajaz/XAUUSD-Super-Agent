from datetime import datetime, timezone
import math
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

import backtest
import database
from backtest import (
    BacktestTrade,
    Backtester,
    analyze_results,
    confluence_score,
    detect_regime,
    monte_carlo,
)
from patterns import Direction
from patterns import detect_volume


def _trade(outcome, pnl, strategy="Custom Alpha", ident=1):
    return BacktestTrade(
        id=ident,
        strategy=strategy,
        ptype="CHART",
        direction="BUY",
        timeframe="M5",
        entry=100.0,
        stop_loss=99.0,
        take_profit=102.0,
        rr=2.0,
        confidence=80.0,
        bar_index=ident,
        timestamp="2026-01-01T00:00:00Z",
        outcome=outcome,
        pnl_r=pnl,
    )


class V252IntegrityTests(unittest.TestCase):
    def test_legacy_analytics_censor_expired_records(self):
        stats = analyze_results([
            _trade("win", 2.0, ident=1),
            _trade("loss", -1.0, ident=2),
            _trade("expired", 9.0, ident=3),
        ])
        self.assertEqual(stats["all_records"], 3)
        self.assertEqual(stats["total_trades"], 2)
        self.assertEqual(stats["expired"], 1)
        self.assertEqual(stats["win_rate"], 50.0)
        self.assertEqual(stats["total_r"], 1.0)
        self.assertEqual(len(stats["equity_curve"]), 2)

    def test_profit_factor_is_undefined_without_losses(self):
        self.assertIsNone(analyze_results([_trade("win", 2.0)])["profit_factor"])

    def test_custom_strategy_names_do_not_collapse(self):
        stats = analyze_results([
            _trade("win", 1.0, "Custom Alpha", 1),
            _trade("loss", -1.0, "Custom Beta", 2),
        ])
        self.assertEqual(set(stats["by_strategy"]), {"Custom Alpha", "Custom Beta"})

    def test_first_bar_exit_counts_as_one_bar(self):
        frame = pd.DataFrame(
            {"High": [102.5], "Low": [99.5], "Close": [102.0]}
        )
        trade = _trade("pending", 0.0)
        Backtester(lookback_bars=1, min_bars_forward=1)._simulate(trade, frame, 0)
        self.assertEqual(trade.outcome, "win")
        self.assertEqual(trade.bars_held, 1)

    def test_recurring_setup_is_not_suppressed_forever(self):
        index = pd.date_range("2026-01-01", periods=310, freq="5min", tz="UTC")
        frame = pd.DataFrame(
            {"Open": 100.0, "High": 100.2, "Low": 99.8, "Close": 100.0},
            index=index,
        )
        pattern = SimpleNamespace(
            name="Recurring Setup",
            direction=Direction.BULLISH,
            confidence=80.0,
            entry=100.0,
            stop_loss=99.0,
            take_profit=101.0,
            rr=1.0,
            signal="BUY",
            ptype=SimpleNamespace(value="CHART"),
        )
        def current_pattern(history, tf):
            pattern.timestamp = history.index[-1].to_pydatetime()
            pattern.timeframe = tf
            return [pattern]
        with patch.object(backtest, "scan_all", side_effect=current_pattern):
            trades = Backtester(200, 30).run(frame, "M5")
        self.assertGreaterEqual(len(trades), 3)

    def test_regime_is_scale_independent_and_validates_geometry(self):
        base = np.linspace(100, 110, 80)
        frame = pd.DataFrame(
            {"High": base + 1, "Low": base - 1, "Close": base}
        )
        self.assertNotEqual(detect_regime(frame)["regime"], "VOLATILE")
        broken = frame.copy()
        broken.loc[10, "High"] = broken.loc[10, "Low"] - 1
        with self.assertRaises(ValueError):
            detect_regime(broken)

    def test_monte_carlo_rejects_nonfinite_and_wrong_signs(self):
        with self.assertRaises(ValueError):
            monte_carlo(50, math.nan, -1)
        with self.assertRaises(ValueError):
            monte_carlo(50, -1, -1)
        with self.assertRaises(ValueError):
            monte_carlo(50, 1, 1)
        with self.assertRaises(ValueError):
            monte_carlo(50, 1, -1, n_trades=2.5)

    def test_confluence_copy_never_instructs_execution_or_full_size(self):
        signal = SimpleNamespace(
            direction=Direction.BULLISH,
            name="EMA Stack",
            ptype=SimpleNamespace(value="CHART"),
        )
        action = confluence_score([signal], "BUY")["action"].lower()
        self.assertNotIn("take the trade", action)
        self.assertNotIn("full size", action)

    def test_tick_resolution_uses_executable_side_and_true_tick_position(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(database, "DB_PATH", Path(folder) / "scanner.db"):
                database.init_db()
                fired = time.time() - 10
                conn = database.get_conn()
                conn.execute(
                    """INSERT INTO setups
                    (fired_at,fired_ts,name,direction,timeframe,entry,stop_loss,
                     take_profit,confidence)
                    VALUES (?,?,?,?,?,?,?,?,?)""",
                    ("2026-01-01T00:00:00Z", fired, "spread test", "BUY", "M5",
                     100.0, 99.0, 101.0, 80.0),
                )
                conn.execute(
                    "INSERT INTO price_ticks (ts,price,bid,ask,observed_utc,time_basis) VALUES (?,?,?,?,?,?)",
                    (fired + 1, 101.0, 100.8, 101.2, datetime.fromtimestamp(fired+1, timezone.utc).isoformat(), "broker_observed"),
                )
                conn.execute(
                    "INSERT INTO price_ticks (ts,price,bid,ask,observed_utc,time_basis) VALUES (?,?,?,?,?,?)",
                    (fired + 2, 99.0, 99.0, 99.2, datetime.fromtimestamp(fired+2, timezone.utc).isoformat(), "broker_observed"),
                )
                conn.commit()
                conn.close()
                database.resolve_pending_via_ticks()
                conn = database.get_conn()
                row = dict(conn.execute("SELECT * FROM setups").fetchone())
                conn.close()
        self.assertEqual(row["outcome"], "loss")
        self.assertEqual(row["bars_to_exit"], 2)
        self.assertAlmostEqual(row["max_favorable"], 0.8)
        self.assertGreaterEqual(row["max_adverse"], 1.0)

    def test_database_profit_factor_is_undefined_without_losses(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(database, "DB_PATH", Path(folder) / "scanner.db"):
                database.init_db()
                conn = database.get_conn()
                conn.execute(
                    """INSERT INTO setups
                    (fired_at,fired_ts,name,direction,timeframe,entry,stop_loss,
                     take_profit,confidence,outcome,pnl_r)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                    ("2026-01-01T00:00:00Z", 1.0, "only win", "BUY", "M5",
                     100.0, 99.0, 102.0, 80.0, "win", 2.0),
                )
                conn.commit()
                conn.close()
                stats = database.get_backtest_analytics()
        self.assertIsNone(stats["profit_factor"])

    def test_vwap_detector_is_not_silently_disabled(self):
        index = pd.date_range("2026-01-01", periods=40, freq="5min", tz="UTC")
        close = np.linspace(100, 104, 40)
        frame = pd.DataFrame(
            {
                "Open": close - 0.1,
                "High": close + 0.5,
                "Low": close - 0.5,
                "Close": close,
                "Volume": np.arange(1, 41, dtype=float),
            },
            index=index,
        )
        names = {signal.name for signal in detect_volume(frame, "M5")}
        self.assertIn("VWAP Position", names)


if __name__ == "__main__":
    unittest.main()