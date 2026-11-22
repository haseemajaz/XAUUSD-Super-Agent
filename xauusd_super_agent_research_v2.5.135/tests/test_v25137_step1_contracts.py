"""v2.5.137 Step 1 — contracts & determinism regression tests.

Turns the v2.5.137 audit's reproduced probes into permanent tests:
- the 4 mutated analytics packets must NOT classify as ready;
- isFresh must fail closed on contradictory top-level metadata and on a
  missing publication_id;
- saved-lead selection must be input-order independent, and ambiguous
  same-identity conflicting levels must be withheld.
"""
import json
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import database as db
import server

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 11, 18, 10, 30, tzinfo=timezone.utc)


def _valid_packet():
    trades = [
        {"id": 1, "name": "Support-Flip", "direction": "BUY", "timeframe": "M5",
         "grade": "B", "confidence": 80, "entry": 100.0, "stop_loss": 99.0,
         "take_profit": 102.0, "rr": 2.0, "outcome": "win", "pnl_r": 2.0,
         "fired_ts": 1000, "fired_at": "2026-11-18T10:00:00", "exit_ts": "2026-11-18T10:30:00",
         "resolution_method": "sampled_bid_ask", "scoring_policy": "exclusive-matching-v2"},
        {"id": 2, "name": "Support-Flip", "direction": "BUY", "timeframe": "M5",
         "grade": "B", "confidence": 80, "entry": 100.0, "stop_loss": 99.0,
         "take_profit": 102.0, "rr": 2.0, "outcome": "loss", "pnl_r": -1.0,
         "fired_ts": 2000, "fired_at": "2026-11-18T11:00:00", "exit_ts": "2026-11-18T11:30:00",
         "resolution_method": "sampled_bid_ask", "scoring_policy": "exclusive-matching-v2"},
    ]
    return db._analytics_from_trades(trades, {"status": "OFFLINE_UNBOUND", "legacy_adoption": False})  # v2.5.140: classify() validates the profile claim; a bare string is a forged identity


def _classify_with_node(packet):
    script = (
        "const m=require(process.argv[1]);"
        "const d=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8'));"
        "process.stdout.write(m.classify(d,true).kind);"
    )
    with tempfile.NamedTemporaryFile(
        "w", suffix=".json", delete=False, dir="/home/hatch/workspace/.tmp-v25137"
    ) as fh:
        json.dump(packet, fh)
        name = fh.name
    out = subprocess.run(
        ["node", "-e", script, str(ROOT / "static" / "stored_outcomes.js"), name],
        capture_output=True, text=True, timeout=60,
    )
    return out.stdout.strip()


class AnalyticsContractTests(unittest.TestCase):
    def test_valid_packet_is_ready(self):
        self.assertEqual(_classify_with_node(_valid_packet()), "ready")

    def test_mutated_packets_are_not_ready(self):
        base = _valid_packet()
        mutations = {}
        m = json.loads(json.dumps(base)); m["total_r"] = 999; m["expectancy"] = -999
        mutations["total_r/expectancy contradiction"] = m
        m = json.loads(json.dumps(base)); m["equity_curve"][-1]["cum_r"] = -999
        mutations["final cumulative contradiction"] = m
        m = json.loads(json.dumps(base)); m["curve_order"] = "resolution_order"
        mutations["unsupported curve_order"] = m
        m = json.loads(json.dumps(base))
        for cohort in m["grade_cohorts"]:
            for g in cohort["by_grade"].values():
                g["wins"] = 0
        mutations["cohort wins zeroed"] = m
        for label, packet in mutations.items():
            self.assertNotEqual(_classify_with_node(packet), "ready", label)


def _fresh_state():
    pub = {
        "publication_id": "a" * 32,
        "last_scan_epoch": 1000.0, "last_quote_epoch": 1000.0,
        "max_scan_age_seconds": 120, "scan_count": 42,
        "account_identity_sha256": "b" * 64, "symbol": "XAUUSD",
    }
    return {
        "connected": True, "ready": True, "stale": False,
        "symbol": "XAUUSD", "account_identity_sha256": "b" * 64,
        "scan_count": 42, "last_scan_epoch": 1000.0, "last_quote_epoch": 1000.0,
        "price": 2000.0, "bid": 1999.9, "ask": 2000.1, "spread": 0.2,
        "publication": pub,
    }


def _is_fresh_with_node(state):
    script = (
        "const m=require(process.argv[1]);"
        "const d=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8'));"
        "process.stdout.write(String(m.isFresh(d,1000)));"
    )
    with tempfile.NamedTemporaryFile(
        "w", suffix=".json", delete=False, dir="/home/hatch/workspace/.tmp-v25137"
    ) as fh:
        json.dump(state, fh)
        name = fh.name
    out = subprocess.run(
        ["node", "-e", script, str(ROOT / "static" / "live_safety.js"), name],
        capture_output=True, text=True, timeout=60,
    )
    return out.stdout.strip()


class FeedMetadataTests(unittest.TestCase):
    def test_consistent_state_is_fresh(self):
        self.assertEqual(_is_fresh_with_node(_fresh_state()), "true")

    def test_contradictory_top_level_fails_closed(self):
        s = _fresh_state(); s["scan_count"] = 7
        self.assertEqual(_is_fresh_with_node(s), "false")
        s = _fresh_state(); s["last_scan_epoch"] = 10.0
        self.assertEqual(_is_fresh_with_node(s), "false")

    def test_missing_publication_id_fails_closed(self):
        s = _fresh_state(); del s["publication"]["publication_id"]
        self.assertEqual(_is_fresh_with_node(s), "false")


def _row(name, direction="BULLISH", tf="M5", confidence=80, rr=2.0, typ="INDICATOR", entry=100.0):
    return {"name": name, "direction": direction, "timeframe": tf,
            "confidence": confidence, "rr": rr, "type": typ,
            "entry": entry, "sl": entry - 1.0, "tp": entry + 2.0,
            "signal": "BUY" if direction == "BULLISH" else "SELL", "notes": ""}


def _capture(signals):
    captured = []
    with patch.object(server, "DB_AVAILABLE", True), patch.object(
        server, "save_setup", side_effect=lambda x, **k: captured.append(x) or 1
    ):
        server._save_best_setups_to_db(signals, [], NOW)
    return captured


class LeadDeterminismTests(unittest.TestCase):
    def test_tied_different_names_order_independent(self):
        a = [_row("Support-Flip", entry=100.0), _row("Consolidation Breakout", entry=110.0),
             _row("EMA Stack"), _row("RSI")]
        b = list(reversed(a))
        ca, cb = _capture(a), _capture(b)
        self.assertEqual(len(ca), 1); self.assertEqual(len(cb), 1)
        self.assertEqual(ca[0]["entry"], cb[0]["entry"])

    def test_ambiguous_same_identity_conflict_withheld(self):
        a = [_row("Support-Flip", entry=100.0), _row("Support-Flip", entry=110.0),
             _row("EMA Stack"), _row("RSI")]
        self.assertEqual(_capture(a), [])
        self.assertEqual(_capture(list(reversed(a))), [])


if __name__ == "__main__":
    unittest.main()
