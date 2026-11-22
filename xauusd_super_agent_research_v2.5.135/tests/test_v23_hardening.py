import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

import database
from backtest import BacktestCancelled, Backtester
from build_info import VERSION, configuration_fingerprint, provenance
import operational_log


class V23HardeningTests(unittest.TestCase):
    def test_build_identity_and_configuration_fingerprint_are_stable(self):
        left = {"timeframes": ["M5", "H1"], "risk_pct": 1.0}
        right = {"risk_pct": 1.0, "timeframes": ["M5", "H1"]}
        self.assertEqual(VERSION, "2.5.142")
        self.assertEqual(
            configuration_fingerprint(left),
            configuration_fingerprint(right),
        )
        metadata = provenance(left, broker="demo")
        self.assertEqual(metadata["build_version"], "2.5.142")
        self.assertEqual(metadata["broker"], "demo")
        self.assertEqual(len(metadata["configuration_sha256"]), 64)

    def test_backtester_cancels_before_expensive_pattern_scan(self):
        rows = 240
        frame = pd.DataFrame(
            {
                "Open": [2000.0] * rows,
                "High": [2001.0] * rows,
                "Low": [1999.0] * rows,
                "Close": [2000.0] * rows,
                "Volume": [100.0] * rows,
            }
        )
        with self.assertRaises(BacktestCancelled):
            Backtester(lookback_bars=150, min_bars_forward=30).run(
                frame, "M5", cancel_check=lambda: True
            )

    def test_schema_version_is_recorded_and_newer_schema_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            db_path = Path(folder) / "scanner.db"
            with patch.object(database, "DB_PATH", db_path):
                database.init_db()
                conn = sqlite3.connect(db_path)
                self.assertEqual(
                    conn.execute("PRAGMA user_version").fetchone()[0],
                    database.SCHEMA_VERSION,
                )
                conn.execute(
                    f"PRAGMA user_version={database.SCHEMA_VERSION + 1}"
                )
                conn.close()
                with self.assertRaises(RuntimeError):
                    database.init_db()

    def test_backup_retention_is_bounded_and_invalid_setting_is_safe(self):
        with tempfile.TemporaryDirectory() as folder:
            data_dir = Path(folder)
            for index in range(5):
                path = data_dir / f"scanner_backup_{index}.db"
                path.write_bytes(str(index).encode())
                os.utime(path, (index + 1, index + 1))
            with patch.object(database, "DATA_DIR", data_dir), patch.dict(
                os.environ, {"XAUUSD_BACKUP_RETENTION": "2"}
            ):
                removed = database._prune_database_backups()
                self.assertEqual(len(removed), 3)
                self.assertEqual(
                    len(list(data_dir.glob("scanner_backup_*.db"))), 2
                )
            with patch.dict(
                os.environ, {"XAUUSD_BACKUP_RETENTION": "not-a-number"}
            ):
                self.assertEqual(
                    database._backup_retention(),
                    database.DEFAULT_BACKUP_RETENTION,
                )

    def test_server_exposes_cooperative_backtest_cancellation(self):
        root = Path(__file__).resolve().parents[1]
        source = (root / "server.py").read_text(encoding="utf-8")
        interface = (root / "backtest.html").read_text(encoding="utf-8") + (root / "static" / "backtest_page.js").read_text(encoding="utf-8")
        self.assertIn('"/api/backtest/cancel"', source)
        self.assertIn("bt_cancel_event.set()", source)
        self.assertIn("cancel_check=bt_cancel_event.is_set", source)
        self.assertIn("cancelBacktest()", interface)
        self.assertIn("/api/backtest/cancel", interface)

    def test_recoverable_warning_is_rate_limited_by_key(self):
        with patch.object(operational_log._LOGGER, "warning") as warning:
            operational_log._LAST_EMITTED.clear()
            self.assertTrue(
                operational_log.warn_rate_limited(
                    "same-key", "first", interval_seconds=60
                )
            )
            self.assertFalse(
                operational_log.warn_rate_limited(
                    "same-key", "second", interval_seconds=60
                )
            )
            warning.assert_called_once_with("first")


if __name__ == "__main__":
    unittest.main()