"""v2.5.142 FE3 — periodic research digest (digest_cli.py).

The digest renders the reconciled analytics packet into one
standalone HTML file. Its honesty states are inherited from the
packet's own published fields — these tests pin that a PRELIMINARY
packet is badged, a witness-less >50-trade packet is headed
"Partially verified" (never upgraded), an empty history produces an
honest empty digest, and the output references nothing external.
Period semantics are tested at the query layer
(database.setups_resolved_since) against a seeded database.
"""
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import database as db
import digest_cli

ROOT = Path(__file__).resolve().parents[1]
TMP = str(Path.home() / "workspace" / ".tmp-v25142b" / "work")


def setUpModule():
    Path(TMP).mkdir(parents=True, exist_ok=True)


def _packet(**overrides):
    packet = {
        "ready": True, "total_trades": 12, "wins": 7, "losses": 5,
        "win_rate": 58.3, "total_r": 4.5, "expectancy": 0.375,
        "profit_factor": 1.9, "max_drawdown_r": 2.5,
        "sample_gate": {"label": "PRELIMINARY", "completed": 12},
        "coverage": {"observed-crossing": 9,
                     "insufficient-or-unknown": 3, "expiry": 0,
                     "error": 0, "unknown": 0},
        "pending": 2,
    }
    packet.update(overrides)
    return packet


def _collect_with(packet, resolved=(), cycles=None, stats=None):
    with patch.object(digest_cli.database, "get_backtest_analytics",
                      lambda: packet), \
            patch.object(digest_cli.database, "get_db_stats",
                         lambda: stats if stats is not None
                         else {"pending": 2}), \
            patch.object(digest_cli.database, "setups_resolved_since",
                         lambda since: list(resolved)), \
            patch.object(digest_cli.database, "cycle_summary_since",
                         lambda since: cycles if cycles is not None
                         else {"total": 0}):
        return digest_cli.collect(timedelta(days=7))


class HeadlineStateTests(unittest.TestCase):
    def test_preliminary_packet_is_badged(self):
        kind, label = digest_cli.headline_state(_packet())
        self.assertEqual(kind, "preliminary")
        self.assertIn("PRELIMINARY", label)

    def test_witnessless_long_history_is_partial(self):
        packet = _packet(total_trades=120,
                         sample_gate={"label": "OBSERVATIONAL"})
        kind, label = digest_cli.headline_state(packet)
        self.assertEqual((kind, label), ("partial", "Partially verified"))

    def test_witnessed_long_history_is_ready(self):
        packet = _packet(total_trades=120,
                         sample_gate={"label": "OBSERVATIONAL"},
                         curve_witness={"max_win_r": 2.0},
                         curve_segments=[{"trades": 50, "cum_r": 1.0}])
        self.assertEqual(digest_cli.headline_state(packet)[0], "ready")

    def test_not_ready_is_empty_and_error_is_unavailable(self):
        self.assertEqual(
            digest_cli.headline_state({"ready": False, "total": 0})[0],
            "empty")
        self.assertEqual(
            digest_cli.headline_state({"error": "boom"})[0], "unavailable")
        self.assertEqual(digest_cli.headline_state(None)[0], "unavailable")


class RenderTests(unittest.TestCase):
    def test_digest_renders_fixture_packet(self):
        resolved = [
            {"outcome": "win", "grade": "A", "pnl_r": 1.5},
            {"outcome": "loss", "grade": "A", "pnl_r": -1.0},
            {"outcome": "win", "grade": "B", "pnl_r": 2.0},
        ]
        cycles = {"total": 9, "committed": 7,
                  "committed_after_recovery": 1,
                  "recovered_incomplete": 1, "staged": 0}
        summary = _collect_with(_packet(), resolved, cycles)
        self.assertEqual(summary["period_resolved"]["total"], 3)
        self.assertEqual(summary["period_resolved"]["total_r"], 2.5)
        self.assertEqual(summary["period_resolved"]["by_grade"]["A"],
                         {"total": 2, "wins": 1, "total_r": 0.5})
        page = digest_cli.render_html(summary)
        self.assertIn("PRELIMINARY", page)
        self.assertIn("Headline analytics", page)
        self.assertIn("58.3%", page)
        self.assertIn("Quote coverage", page)
        self.assertIn("observed-crossing: 9", page)
        self.assertIn("committed after recovery", page)
        self.assertIn("Research, not advice", page)
        self.assertIn("do not authenticate the source", page)

    def test_partial_state_renders_distinctly(self):
        packet = _packet(total_trades=120,
                         sample_gate={"label": "OBSERVATIONAL"})
        summary = _collect_with(packet)
        self.assertEqual(summary["headline"]["state"], "partial")
        page = digest_cli.render_html(summary)
        self.assertIn("Partially verified", page)

    def test_empty_period_is_an_honest_empty_digest(self):
        summary = _collect_with({"ready": False, "total": 0,
                                 "message": "No setups stored yet."})
        page = digest_cli.render_html(summary)
        self.assertIn("No setups resolved in this period", page)
        self.assertIn("never as zero performance", page)
        self.assertNotIn("Headline analytics", page)

    def test_output_is_standalone(self):
        page = digest_cli.render_html(_collect_with(_packet()))
        self.assertNotIn("http://", page)
        self.assertNotIn("https://", page)
        self.assertNotIn("<link", page)
        self.assertNotIn("<script", page)
        self.assertNotIn("src=", page)
        # Token values are inlined, not referenced.
        self.assertIn("--bg:#f3f5f7", page)

    def test_main_writes_output_file(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            dest = Path(folder) / "digest.html"
            with patch.object(digest_cli.database,
                              "get_backtest_analytics",
                              lambda: _packet()), \
                    patch.object(digest_cli.database, "get_db_stats",
                                 lambda: {"pending": 0}), \
                    patch.object(digest_cli.database,
                                 "setups_resolved_since", lambda since: []), \
                    patch.object(digest_cli.database,
                                 "cycle_summary_since",
                                 lambda since: {"total": 0}):
                code = digest_cli.main(["--period", "7d",
                                        "--output", str(dest)])
            self.assertEqual(code, 0)
            self.assertIn("XAUUSD research digest",
                          dest.read_text(encoding="utf-8"))

    def test_bad_period_is_a_usage_error(self):
        self.assertEqual(digest_cli.main(["--period", "weekly"]), 2)


class PeriodQueryTests(unittest.TestCase):
    def _db(self, folder):
        patchers = [patch.object(db, "DB_PATH", Path(folder) / "scanner.db"),
                    patch.object(db, "DATA_DIR", Path(folder))]
        for p in patchers:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in patchers])
        db.init_db()

    def _insert(self, folder, name, outcome, exit_ts, pnl_r):
        conn = sqlite3.connect(str(Path(folder) / "scanner.db"))
        cols = [r[1] for r in conn.execute("PRAGMA table_info(setups)")]
        row = {c: "" for c in cols}
        row.update({"fired_at": "2026-11-20T00:00:00+00:00", "fired_ts": 1.0,
                    "name": name, "direction": "BUY", "timeframe": "M15",
                    "outcome": outcome, "exit_ts": exit_ts, "pnl_r": pnl_r,
                    "grade": "A", "confidence": 80.0, "entry": 2400.0,
                    "stop_loss": 2395.0, "take_profit": 2410.0, "rr": 2.0})
        keys = [c for c in cols if c != "id"]
        conn.execute(
            f"INSERT INTO setups({','.join(keys)}) "
            f"VALUES ({','.join('?' * len(keys))})",
            [row[k] for k in keys])
        conn.commit()
        conn.close()

    def test_resolved_since_window(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            since = (datetime.now(timezone.utc)
                     - timedelta(days=7)).isoformat()
            recent = (datetime.now(timezone.utc)
                      - timedelta(days=1)).isoformat()
            self._insert(folder, "in-window", "win", recent, 1.5)
            self._insert(folder, "old", "loss",
                         "2026-01-01T00:00:00+00:00", -1.0)
            self._insert(folder, "pending-one", "pending", "", 0.0)
            rows = db.setups_resolved_since(since)
            self.assertEqual([r["name"] for r in rows], ["in-window"])
            self.assertEqual(rows[0]["pnl_r"], 1.5)


if __name__ == "__main__":
    unittest.main()
