import unittest
from types import SimpleNamespace
import pandas as pd

from event_backtester import BacktestConfig, EventBacktester


def pat(side="BUY", confidence=80):
    return SimpleNamespace(
        signal=side,
        confidence=confidence,
        entry=100.0,
        stop_loss=99.0 if side == "BUY" else 101.0,
        take_profit=102.0 if side == "BUY" else 98.0,
        name="unit-pattern",
    )


class EventBacktesterTests(unittest.TestCase):
    def frame(self, rows):
        return pd.DataFrame(
            rows,
            columns=["Open", "High", "Low", "Close"],
            index=pd.date_range("2025-01-01", periods=len(rows), freq="15min", tz="UTC"),
        )

    def test_signal_close_enters_next_bar_open(self):
        df = self.frame([
            (100, 100.5, 99.5, 100),
            (100, 100.5, 99.5, 100),
            (101, 103.5, 100.5, 103),
            (103, 103, 102, 102.5),
        ])
        cfg = BacktestConfig(
            warmup_bars=2, spread=0.2, slippage=0.1,
            max_hold_bars=2,
        )
        trades = EventBacktester(cfg).run(df, lambda history: [pat()])
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0].signal_time, df.index[1])
        self.assertEqual(trades[0].entry_time, df.index[2])
        self.assertEqual(trades[0].entry, 101.2)
        self.assertEqual(trades[0].exit_reason, "TARGET")

    def test_same_bar_stop_and_target_uses_stop(self):
        df = self.frame([
            (100, 100.5, 99.5, 100),
            (100, 100.5, 99.5, 100),
            (101, 103.5, 99.5, 101),
        ])
        cfg = BacktestConfig(
            warmup_bars=2, spread=0, slippage=0,
            max_hold_bars=1, conservative_same_bar=True,
        )
        trade = EventBacktester(cfg).run(df, lambda history: [pat()])[0]
        self.assertEqual(trade.exit_reason, "STOP_SAME_BAR")
        self.assertLess(trade.pnl_r, 0)

    def test_costs_reduce_result(self):
        df = self.frame([
            (100, 100.5, 99.5, 100),
            (100, 100.5, 99.5, 100),
            (101, 103.5, 100.5, 103),
        ])
        free = BacktestConfig(warmup_bars=2, spread=0, slippage=0)
        costly = BacktestConfig(warmup_bars=2, spread=0.4, slippage=0.1)
        a = EventBacktester(free).run(df, lambda history: [pat()])[0]
        b = EventBacktester(costly).run(df, lambda history: [pat()])[0]
        self.assertLess(b.pnl_r, a.pnl_r)


if __name__ == "__main__":
    unittest.main()