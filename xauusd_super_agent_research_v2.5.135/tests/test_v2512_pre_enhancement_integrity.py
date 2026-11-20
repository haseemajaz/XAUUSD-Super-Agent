import math
import multiprocessing
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from analysis_export import build_export_snapshot, render_text
from audit_log import AuditLogger
from candle_matrix import build_candle_matrix
from drift_monitor import DriftMonitor
from trade_ledger import TradeLedger
from trade_radar import scan_trade_radar


def _audit_worker(path, start, count):
    logger = AuditLogger(path)
    for index in range(start, start + count):
        logger.write("worker_event", {"index": index})


def _frame(rows=140):
    index = pd.date_range("2026-10-01", periods=rows, freq="15min", tz="UTC")
    close = 2300 + np.linspace(0, 20, rows)
    return pd.DataFrame(
        {
            "Open": close - 0.05,
            "High": close + 1,
            "Low": close - 1,
            "Close": close,
            "Volume": np.linspace(100, 150, rows),
        },
        index=index,
    )


def _empty_packet():
    return SimpleNamespace(to_dict=lambda: {})


class V2512PreEnhancementIntegrityTests(unittest.TestCase):
    def test_audit_chain_is_serialized_across_processes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "audit.jsonl"
            processes = [
                multiprocessing.Process(
                    target=_audit_worker, args=(path, worker * 10, 10)
                )
                for worker in range(4)
            ]
            for process in processes:
                process.start()
            for process in processes:
                process.join(10)
                self.assertEqual(process.exitcode, 0)
            verification = AuditLogger.verify(path)
            self.assertEqual(verification["records"], 40)

    def test_ledger_creates_consistent_backup_before_migration(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "legacy.db"
            db = sqlite3.connect(path)
            db.execute("""CREATE TABLE trades (
                id INTEGER PRIMARY KEY, signal_id TEXT UNIQUE NOT NULL,
                status TEXT NOT NULL, side TEXT NOT NULL, symbol TEXT NOT NULL,
                timeframe TEXT, pattern TEXT, opened_utc TEXT NOT NULL,
                entry REAL, stop_loss REAL, take_profit REAL, lots REAL,
                current_price REAL, mfe_r REAL DEFAULT 0, mae_r REAL DEFAULT 0,
                closed_utc TEXT, exit_price REAL, pnl_r REAL, close_reason TEXT
            )""")
            db.execute("""INSERT INTO trades
                (id,signal_id,status,side,symbol,opened_utc)
                VALUES (1,'legacy','OPEN','BUY','XAUUSD','2026-01-01T00:00:00Z')
            """)
            db.execute("PRAGMA user_version=0")
            db.commit()
            db.close()

            ledger = TradeLedger(path)
            backup = ledger.migration_backup_path
            try:
                self.assertIsNotNone(backup)
                self.assertTrue(backup.exists())
                live_columns = {
                    row[1] for row in ledger.db.execute("PRAGMA table_info(trades)")
                }
                self.assertIn("risk_pct", live_columns)
            finally:
                ledger.close()

            archived = sqlite3.connect(backup)
            try:
                archived_columns = {
                    row[1] for row in archived.execute("PRAGMA table_info(trades)")
                }
                self.assertNotIn("risk_pct", archived_columns)
                self.assertEqual(
                    archived.execute("SELECT COUNT(*) FROM trades").fetchone()[0],
                    1,
                )
            finally:
                archived.close()

    def test_new_ledger_does_not_create_redundant_migration_backup(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger = TradeLedger(Path(folder) / "new.db")
            try:
                self.assertIsNone(ledger.migration_backup_path)
            finally:
                ledger.close()

    def test_drift_uses_recent_window_and_reports_prior_baseline(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger = TradeLedger(Path(folder) / "drift.db")
            try:
                with ledger.db:
                    for index, pnl in enumerate([1.0] * 20 + [-1.0] * 5):
                        signal_id = f"drift-{index}"
                        ledger.db.execute(
                            """INSERT INTO signals
                            (signal_id,created_utc,pattern) VALUES (?,?,?)""",
                            (signal_id, f"2026-01-{index + 1:02d}", "Windowed"),
                        )
                        ledger.db.execute(
                            """INSERT INTO trades
                            (signal_id,status,side,symbol,pattern,opened_utc,closed_utc,pnl_r)
                            VALUES (?,?,?,?,?,?,?,?)""",
                            (
                                signal_id, "WIN" if pnl > 0 else "LOSS",
                                "BUY", "XAUUSD", "Windowed",
                                f"2026-01-{index + 1:02d}T00:00:00Z",
                                f"2026-01-{index + 1:02d}T01:00:00Z", pnl,
                            ),
                        )
                decision = DriftMonitor(
                    ledger, min_trades=5, recent_trades=5,
                    baseline_trades=20,
                ).evaluate("Windowed")
            finally:
                ledger.close()
        self.assertTrue(decision.quarantined)
        self.assertEqual(decision.sample_size, 5)
        self.assertEqual(decision.total_sample_size, 25)
        self.assertEqual(decision.expectancy_r, -1.0)
        self.assertEqual(decision.baseline_expectancy_r, 1.0)
        self.assertEqual(decision.expectancy_change_r, -2.0)

    def test_export_includes_source_identity_and_per_timeframe_cutoffs(self):
        frame = _frame(60)
        empty = _empty_packet()
        snapshot = build_export_snapshot(
            symbol="XAUUSDm",
            df_map={"M15": frame},
            filtered={},
            intelligence=empty,
            radar=empty,
            candle_matrix=empty,
            fib_fvg=empty,
            source_metadata={
                "provider": "MetaTrader 5",
                "broker": "Demo Broker",
                "server": "Demo-1",
                "terminal_build": 5000,
                "symbol": "XAUUSDm",
                "login": 123456,
            },
        )
        self.assertEqual(snapshot["source"]["server"], "Demo-1")
        self.assertNotIn("login", snapshot["source"])
        self.assertEqual(
            snapshot["data_cutoffs_utc"]["M15"], frame.index[-1].isoformat()
        )
        self.assertIn("Per-timeframe data cutoffs UTC", render_text(snapshot))

        local_frame = frame.copy()
        local_frame.index = local_frame.index.tz_convert("Asia/Karachi")
        local_snapshot = build_export_snapshot(
            symbol="XAUUSDm",
            df_map={"M15": local_frame},
            filtered={},
            intelligence=empty,
            radar=empty,
            candle_matrix=empty,
            fib_fvg=empty,
        )
        self.assertTrue(
            local_snapshot["data_cutoffs_utc"]["M15"].endswith("+00:00")
        )

    def test_radar_rejects_malformed_source_frames_directly(self):
        valid = _frame()
        matrix = build_candle_matrix({"H1": valid}, ["H1"])
        naive = valid.copy()
        naive.index = naive.index.tz_localize(None)
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            scan_trade_radar({"H1": naive}, matrix)

    def test_radar_rejects_nonfinite_and_unknown_packet_values(self):
        frame = _frame()
        matrix = build_candle_matrix({"H1": frame}, ["H1"])
        with self.assertRaisesRegex(ValueError, "must be finite"):
            scan_trade_radar(
                {"H1": frame}, matrix,
                fib_fvg={"timeframes": {"H1": {"current_price": 2300,
                    "atr": 2, "nested": {"bad": math.nan}}}},
            )
        malformed_direction = {
            "timeframes": {"H1": {
                "current_price": 2300,
                "atr": 2,
                "fibonacci": {
                    "impulse_direction": "SIDEWAYS",
                    "distance_to_ote": 0,
                    "ote_low": 2290,
                    "ote_high": 2300,
                    "swing_high": 2310,
                    "swing_low": 2280,
                },
            }}
        }
        with self.assertRaisesRegex(ValueError, "must be UP or DOWN"):
            scan_trade_radar(
                {"H1": frame}, matrix, fib_fvg=malformed_direction
            )

    def test_export_rejects_blank_symbol_and_bad_source_metadata(self):
        empty = _empty_packet()
        arguments = dict(
            symbol="XAUUSD", df_map={"H1": _frame(60)}, filtered={},
            intelligence=empty, radar=empty, candle_matrix=empty,
            fib_fvg=empty,
        )
        with self.assertRaisesRegex(ValueError, "non-empty"):
            build_export_snapshot(**{**arguments, "symbol": "  "})
        with self.assertRaisesRegex(ValueError, "dictionary"):
            build_export_snapshot(**arguments, source_metadata="broker")


if __name__ == "__main__":
    unittest.main()
