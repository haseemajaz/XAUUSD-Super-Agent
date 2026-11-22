"""v2.5.138 Bundle A — close the contract.

Turns the v2.5.138 audit's T1 probes into permanent tests: the second
reconciliation layer in stored_outcomes.js must hide statistics for
packets whose derived fields contradict the counts, plus the Analytics
page clarity wiring (V2) and the MT5 account-print privacy fix (T7).
"""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import database as db
from backtest import BacktestTrade, analyze_results


def _bt_trade(value, ident):
    return BacktestTrade(ident, 'fixture', 'CHART', 'BUY', 'M5', 100., 99.,
                         102., 2., 80., ident, '2026-01-01T00:00:00Z',
                         outcome='win' if value > 0 else 'loss', pnl_r=value)

ROOT = Path(__file__).resolve().parents[1]
TMP = Path("/home/hatch/workspace/.tmp-v25138")
TMP.mkdir(parents=True, exist_ok=True)


def _trade(i, name, tf, outcome, pnl):
    return {"id": i, "name": name, "direction": "BUY", "timeframe": tf,
            "grade": "B", "confidence": 80, "entry": 100.0, "stop_loss": 99.0,
            "take_profit": 102.0, "rr": 2.0, "outcome": outcome, "pnl_r": pnl,
            "fired_ts": 1000 * i, "fired_at": "2026-11-18T10:00:00",
            "exit_ts": "2026-11-18T10:30:00",
            "resolution_method": "sampled_bid_ask",
            "scoring_policy": "exclusive-matching-v2"}


def _packet():
    trades = [
        _trade(1, "Support-Flip", "M5", "win", 2.0),
        _trade(2, "Support-Flip", "M5", "loss", -1.0),
        _trade(3, "EMA Stack", "H1", "loss", -1.0),
        _trade(4, "EMA Stack", "H1", "win", 1.5),
    ]
    return db._analytics_from_trades(trades, {"status": "OFFLINE_UNBOUND", "legacy_adoption": False})  # v2.5.140: classify() validates the profile claim; a bare string is a forged identity


def _classify(packet):
    script = (
        "const m=require(process.argv[1]);"
        "const d=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8'));"
        "process.stdout.write(m.classify(d,true).kind);"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, dir=TMP) as fh:
        json.dump(packet, fh)
        name = fh.name
    out = subprocess.run(
        ["node", "-e", script, str(ROOT / "static" / "stored_outcomes.js"), name],
        capture_output=True, text=True, timeout=60)
    return out.stdout.strip()


def _mutated(fn):
    packet = json.loads(json.dumps(_packet()))
    fn(packet)
    return packet


class Layer2ReconciliationTests(unittest.TestCase):
    def test_valid_packet_is_ready(self):
        self.assertEqual(_classify(_packet()), "ready")

    def test_layer2_mutations_are_not_ready(self):
        def strat_r(p):
            p["by_strategy"][next(iter(p["by_strategy"]))]["total_r"] = 500

        def strat_avg(p):
            key = next(iter(p["by_strategy"]))
            p["by_strategy"][key]["avg_r"] = 99

        def curve_mid_high(p):
            p["equity_curve"][0]["cum_r"] = 999

        def curve_mid_low(p):
            p["equity_curve"][1]["cum_r"] = -500

        def recent_sign(p):
            win = next(t for t in p["recent_trades"] if t["outcome"] == "win")
            win["pnl_r"] = -abs(win["pnl_r"])

        mutations = {
            "avg_win_r inflated": lambda p: p.update(avg_win_r=999),
            "avg_loss_r inflated": lambda p: p.update(avg_loss_r=-999),
            "avg_win_r sign flipped": lambda p: p.update(avg_win_r=-1.5),
            "profit_factor inflated": lambda p: p.update(profit_factor=9999),
            "max_drawdown_r zeroed": lambda p: p.update(max_drawdown_r=0),
            "intermediate curve point high": curve_mid_high,
            "intermediate curve point low": curve_mid_low,
            "group total_r inflated": strat_r,
            "group avg_r inflated": strat_avg,
            "win_rate_ci95 widened": lambda p: p.update(win_rate_ci95=[0, 100]),
            "win_rate_ci95 shifted": lambda p: p.update(win_rate_ci95=[90, 99]),
            "recent pnl sign flipped": recent_sign,
        }
        for label, fn in mutations.items():
            with self.subTest(mutation=label):
                self.assertNotEqual(_classify(_mutated(fn)), "ready", label)


class AnalyticsPageClarityTests(unittest.TestCase):
    def test_backtest_producer_publishes_sample_gate(self):
        packet = analyze_results([_bt_trade(p, i + 1) for i, p in enumerate([2, -1])])
        gate = packet["sample_gate"]
        self.assertEqual(gate["minimum_completed"], 30)
        self.assertEqual(gate["completed"], 2)
        self.assertFalse(gate["ready"])
        self.assertEqual(gate["label"], "PRELIMINARY")

    def test_backtest_page_renders_denominator_and_badge(self):
        html = (ROOT / "backtest.html").read_text()
        js = (ROOT / "static" / "backtest_page.js").read_text()
        self.assertIn('id="an-denominator"', html)
        self.assertIn('id="an-sample-badge"', html)
        self.assertIn("sample_gate", js)
        self.assertIn("Win rate is over completed wins/losses only", js)
        self.assertIn("PRELIMINARY", js)


class AccountPrintPrivacyTests(unittest.TestCase):
    def test_mt5_feed_never_prints_account_identity(self):
        src = (ROOT / "mt5_feed.py").read_text()
        self.assertNotIn("acct.login", src)
        self.assertNotIn("acct.server", src)
        self.assertNotIn("acct.balance", src)
        self.assertIn("[MT5] Account : connected", src)


if __name__ == "__main__":
    unittest.main()
