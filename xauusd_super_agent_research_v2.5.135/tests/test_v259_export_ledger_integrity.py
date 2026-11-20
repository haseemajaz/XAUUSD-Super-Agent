import math
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from analysis_export import build_export_snapshot
from trade_ledger import TradeLedger, utc_now


UTC = timezone.utc


def _empty_packet():
    return SimpleNamespace(to_dict=lambda: {})


def _frame():
    return pd.DataFrame(
        {
            "Open": [100.1234, 100.2234],
            "High": [100.5234, 100.6234],
            "Low": [99.9234, 100.0234],
            "Close": [100.3234, 100.4234],
            "Volume": [100.0, 110.0],
        },
        index=pd.date_range(
            "2026-01-01", periods=2, freq="5min", tz="UTC"
        ),
    )


def _pattern(**updates):
    values = {
        "timeframe": "M5",
        "timestamp": datetime(2026, 1, 1, tzinfo=UTC),
        "name": "ledger boundary",
        "signal": "BUY",
        "confidence": 80.0,
        "_grade": "A",
        "entry": 100.0,
        "stop_loss": 99.0,
        "take_profit": 102.0,
        "rr": 2.0,
        "notes": "",
        "key_levels": [],
    }
    values.update(updates)
    return SimpleNamespace(**values)


def _plan(**updates):
    values = {
        "approved": True,
        "reason": "approved",
        "entry": 100.0,
        "stop_loss": 99.0,
        "take_profit": 102.0,
        "lots": 0.01,
        "risk_amount": 5.0,
        "risk_pct": 0.5,
    }
    values.update(updates)
    return SimpleNamespace(**values)


def _snapshot(frame, filtered=None):
    empty = _empty_packet()
    return build_export_snapshot(
        symbol="XAUUSD",
        df_map={"M5": frame},
        filtered=filtered or {},
        intelligence=empty,
        radar=empty,
        candle_matrix=empty,
        fib_fvg=empty,
    )


class V259ExportLedgerIntegrityTests(unittest.TestCase):
    def test_export_rejects_naive_duplicate_and_malformed_frames(self):
        naive = _frame()
        naive.index = naive.index.tz_localize(None)
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            _snapshot(naive)

        duplicate = _frame()
        duplicate.index = pd.DatetimeIndex(
            [duplicate.index[0], duplicate.index[0]]
        )
        with self.assertRaisesRegex(ValueError, "unique"):
            _snapshot(duplicate)

        malformed = _frame()
        malformed.iloc[-1, malformed.columns.get_loc("High")] = 90.0
        with self.assertRaisesRegex(ValueError, "geometry"):
            _snapshot(malformed)

    def test_export_preserves_sub_cent_price_precision(self):
        snapshot = _snapshot(_frame())
        self.assertEqual(
            snapshot["candles"]["M5"][0]["open"], 100.1234
        )

    def test_export_rejects_signal_group_and_timestamp_mismatch(self):
        with self.assertRaisesRegex(ValueError, "timeframe"):
            _snapshot(
                _frame(), {"H1": [_pattern(timeframe="M5")]}
            )
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            _snapshot(
                _frame(),
                {
                    "M5": [
                        _pattern(timestamp=datetime(2026, 1, 1))
                    ]
                },
            )

    def test_ledger_rejects_invalid_signal_numbers_and_context_nan(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger = TradeLedger(Path(folder) / "ledger.db")
            try:
                with self.assertRaises(ValueError):
                    ledger.record_signal(
                        "XAUUSD", _pattern(confidence=math.nan), _plan(), {}
                    )
                with self.assertRaises(ValueError):
                    ledger.record_signal(
                        "XAUUSD", _pattern(), _plan(), {"value": math.nan}
                    )
            finally:
                ledger.close()

    def test_ledger_rejects_invalid_open_plan_geometry_and_risk(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger = TradeLedger(Path(folder) / "ledger.db")
            try:
                pattern = _pattern()
                signal_id = ledger.record_signal(
                    "XAUUSD", pattern, _plan(), {}
                )
                with self.assertRaises(ValueError):
                    ledger.open_paper_trade(
                        signal_id, "XAUUSD", pattern,
                        _plan(stop_loss=101.0),
                    )
                with self.assertRaises(ValueError):
                    ledger.open_paper_trade(
                        signal_id, "XAUUSD", pattern,
                        _plan(risk_pct=math.nan),
                    )
            finally:
                ledger.close()

    def test_ledger_rejects_invalid_check_and_close_values(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger = TradeLedger(Path(folder) / "ledger.db")
            try:
                pattern = _pattern()
                signal_id = ledger.record_signal(
                    "XAUUSD", pattern, _plan(), {}
                )
                trade_id = ledger.open_paper_trade(
                    signal_id, "XAUUSD", pattern, _plan()
                )
                with self.assertRaises(ValueError):
                    ledger.update_check(
                        trade_id, 100.0, math.nan, 0.0, "monitor"
                    )
                with self.assertRaises(ValueError):
                    ledger.close_trade(
                        trade_id, "UNKNOWN", 100.0, 0.0, "bad"
                    )
                with self.assertRaises(ValueError):
                    ledger.close_trade(
                        trade_id, "WIN", 102.0, math.nan, "bad"
                    )
            finally:
                ledger.close()

    def test_ledger_summary_excludes_expired_and_error_pnl(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger = TradeLedger(Path(folder) / "ledger.db")
            try:
                with ledger.db:
                    for index, (status, pnl) in enumerate(
                        [
                            ("WIN", 2.0), ("LOSS", -1.0),
                            ("EXPIRED", 10.0), ("ERROR", 10.0),
                        ]
                    ):
                        signal_id = f"s{index}"
                        ledger.db.execute(
                            "INSERT INTO signals(signal_id,created_utc) VALUES (?,?)",
                            (signal_id, utc_now()),
                        )
                        ledger.db.execute(
                            """INSERT INTO trades
                            (signal_id,status,side,symbol,opened_utc,pnl_r)
                            VALUES (?,?,?,?,?,?)""",
                            (
                                signal_id, status, "BUY", "XAUUSD",
                                utc_now(), pnl,
                            ),
                        )
                summary = ledger.summary()
            finally:
                ledger.close()
        self.assertEqual(summary["completed"], 2)
        self.assertEqual(summary["total_r"], 1.0)
        self.assertEqual(summary["expectancy_r"], 0.5)


if __name__ == "__main__":
    unittest.main()