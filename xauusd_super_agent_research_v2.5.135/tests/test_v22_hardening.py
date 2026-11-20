import json
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import database
from app_paths import atomic_write_json
from backtest import monte_carlo


class V22HardeningTests(unittest.TestCase):
    def test_atomic_json_supports_concurrent_writers(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "shared.json"
            threads = [
                threading.Thread(target=atomic_write_json, args=(target, {"writer": i}))
                for i in range(12)
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            payload = json.loads(target.read_text(encoding="utf-8"))
            self.assertIn(payload["writer"], range(12))
            self.assertEqual(list(Path(folder).glob("*.tmp")), [])

    def test_monte_carlo_is_reproducible_and_validated(self):
        args = dict(win_rate=52, avg_win_r=1.8, avg_loss_r=-1.0,
                    n_trades=20, n_simulations=30, seed=7)
        self.assertEqual(monte_carlo(**args), monte_carlo(**args))
        self.assertEqual(monte_carlo(**args)["seed"], 7)
        with self.assertRaises(ValueError):
            monte_carlo(101, 1.0, -1.0)

    def test_expired_outcomes_are_censored_not_losses(self):
        with tempfile.TemporaryDirectory() as folder:
            db_path = Path(folder) / "scanner.db"
            with patch.object(database, "DB_PATH", db_path):
                database.init_db()
                conn = database.get_conn()
                base = ("2026-01-01T00:00:00+00:00", 1.0, "test", "", "BUY", "M5",
                        2000.0, 1999.0, 2002.0, 2.0, 80.0, "A", 5, "[]", "", "")
                for index, (outcome, pnl) in enumerate((("win", 2.0), ("loss", -1.0), ("expired", 0.0))):
                    cur = conn.execute("""INSERT INTO setups
                        (fired_at,fired_ts,name,pattern_type,direction,timeframe,entry,
                         stop_loss,take_profit,rr,confidence,grade,confluence_score,
                         confluence_cats,session_name,notes,outcome,pnl_r)
                         VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (*base, outcome, pnl))
                conn.commit(); conn.close()
                stats = database.get_backtest_analytics()
            self.assertEqual(stats["total_trades"], 2)
            self.assertEqual(stats["expired"], 1)
            self.assertEqual(stats["win_rate"], 50.0)
            self.assertEqual(len(stats["win_rate_ci95"]), 2)
            self.assertFalse(stats["sample_gate"]["ready"])

    def test_clear_is_complete_transactional_and_backed_up(self):
        with tempfile.TemporaryDirectory() as folder:
            data_dir = Path(folder)
            db_path = data_dir / "scanner.db"
            with patch.object(database, "DB_PATH", db_path), \
                    patch.object(database, "DATA_DIR", data_dir):
                database.init_db()
                conn = database.get_conn()
                conn.execute("""INSERT INTO all_signals
                    (fired_at,fired_ts,name,direction,timeframe,entry,stop_loss,
                     take_profit,confidence) VALUES (?,?,?,?,?,?,?,?,?)""",
                    ("2026-01-01T00:00:00Z", 1.0, "test", "BUY", "M5",
                     2000, 1999, 2002, 80))
                conn.execute(
                    "INSERT INTO price_ticks (ts,price) VALUES (?,?)",
                    (1.0, 2000.0),
                )
                conn.commit(); conn.close()
                result = database.clear_research_data()
                backup = Path(result["backup_path"])
                self.assertTrue(backup.exists())
                conn = database.get_conn()
                self.assertEqual(
                    conn.execute("SELECT COUNT(*) FROM all_signals").fetchone()[0], 0
                )
                self.assertEqual(
                    conn.execute("SELECT COUNT(*) FROM price_ticks").fetchone()[0], 0
                )
                conn.close()
                archived = sqlite3.connect(backup)
                self.assertEqual(
                    archived.execute("SELECT COUNT(*) FROM all_signals").fetchone()[0], 1
                )
                archived.close()

    def test_server_declares_body_limit_csp_and_safe_clear(self):
        source = (Path(__file__).resolve().parents[1] / "server.py").read_text(encoding="utf-8")
        self.assertIn('MAX_CONTENT_LENGTH', source)
        self.assertIn('Content-Security-Policy', source)
        self.assertIn('clear_research_data()', source)
        self.assertIn("from build_info import VERSION", source)


if __name__ == "__main__":
    unittest.main()
