"""v2.5.140 Bundle A — close the packet, finally.

T1: the v2.5.140 audit's constructed beyond-window exploit (a
fabricated +102R curve step on a genuine 300-trade producer packet,
compensated outside the recent-trades window, with max_drawdown_r
inflated to cover it) must no longer classify 'ready'. The producer
now publishes curve_witness + curve_segments; classify() bounds every
published increment by the witnessed largest win/loss, anchors
in-window segment sums, and ties max_drawdown_r to the witness
peak/trough. A >50-trade packet WITHOUT witnesses classifies
'partial', not 'ready'.

T2: the last displayed-but-unreconciled surfaces — cohort by_grade
total_r cross-sum, recent_trades record sanity (level ordering, rr
consistency, confidence range, timestamp order), and the
research_profile identity shape.

Plus the missing test for the v2.5.139 heartbeat-degraded warning
branch in server.scanner_loop (audit T6): a failing heartbeat_cycle
must warn (rate-limited) and the cycle must still publish and commit.
"""
import ast
import json
import subprocess
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import database as db
import test_v2517_startup_hotfix as fixtures
from audit_log import AuditLogger
from runtime_identity import require_fresh_tick, require_same_account
from signal_lifecycle import evaluate_signal
from test_v2517_startup_hotfix import run_nodes

ROOT = Path(__file__).resolve().parents[1]
TMP = Path("/home/hatch/workspace/.tmp-v25140")
TMP.mkdir(parents=True, exist_ok=True)

PROFILE = {"status": "OFFLINE_UNBOUND", "legacy_adoption": False}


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


def _trade(i, outcome, pnl, **over):
    base = {"id": i, "name": "EMA Stack", "direction": "BUY", "timeframe": "M5",
            "grade": "B", "confidence": 80, "entry": 100.0, "stop_loss": 99.0,
            "take_profit": 102.0, "rr": 2.0, "outcome": outcome, "pnl_r": pnl,
            "fired_ts": 1000 * i, "fired_at": "2026-11-18T10:00:00",
            "exit_ts": "2026-11-18T10:30:00",
            "resolution_method": "sampled_bid_ask",
            "scoring_policy": "exclusive-matching-v2"}
    base.update(over)
    return base


def _packet(n=300):
    trades = [_trade(i, "win" if i % 2 == 0 else "loss",
                     2.0 if i % 2 == 0 else -1.0) for i in range(n)]
    packet = db._analytics_from_trades(trades, PROFILE)
    packet["coverage"] = {"observed-crossing": n}
    return packet


def _mutated(fn, n=300):
    packet = json.loads(json.dumps(_packet(n)))
    fn(packet)
    return packet


class ProducerWitnessTests(unittest.TestCase):
    def test_witness_and_segments_match_history(self):
        packet = _packet(300)
        w = packet["curve_witness"]
        self.assertEqual(w["max_win_r"], 2.0)
        self.assertEqual(w["max_loss_r"], 1.0)
        self.assertEqual(w["dd_peak_r"] - w["dd_trough_r"], packet["max_drawdown_r"])
        self.assertEqual([s["trades"] for s in packet["curve_segments"]],
                         [50, 100, 150, 200, 250, 300])
        self.assertEqual(packet["curve_segments"][-1]["cum_r"], packet["total_r"])

    def test_no_witness_fields_on_empty_packet(self):
        packet = db._analytics_from_trades([], PROFILE)
        self.assertFalse(packet["ready"])


class BeyondWindowCurveTests(unittest.TestCase):
    def test_honest_packets_ready_at_all_sizes(self):
        for n in (4, 50, 51, 60, 200, 300):
            with self.subTest(n=n):
                self.assertEqual(_classify(_packet(n)), "ready")

    def test_audit_spike_is_unavailable(self):
        # The audit's construction, verbatim in spirit: shift the
        # published curve +100 from index 10, ramp it back over
        # indices 100..149 (all outside the last-50 window), and
        # inflate max_drawdown_r to the fabricated visible drawdown.
        def spike(p):
            curve = p["equity_curve"]
            for i in range(10, len(curve)):
                curve[i]["cum_r"] = round(curve[i]["cum_r"] + 100.0, 3)
            for j, i in enumerate(range(100, 150)):
                curve[i]["cum_r"] = round(curve[i]["cum_r"] - 2.0 * (j + 1), 3)
            for i in range(150, len(curve)):
                curve[i]["cum_r"] = round(curve[i]["cum_r"] - 100.0, 3)
            peak = mdd = 0
            for pt in curve:
                peak = max(peak, pt["cum_r"])
                mdd = max(mdd, peak - pt["cum_r"])
            p["max_drawdown_r"] = round(mdd, 2)

        self.assertEqual(_classify(_mutated(spike)), "unavailable")

    def test_witness_mutations_are_unavailable(self):
        mutations = {
            "max_win inflated": lambda p: p["curve_witness"].update(max_win_r=500.0),
            "max_win below average": lambda p: p["curve_witness"].update(max_win_r=1.0),
            "max_loss zeroed": lambda p: p["curve_witness"].update(max_loss_r=0.0),
            "dd witness inconsistent": lambda p: p["curve_witness"].update(dd_trough_r=-50.0),
            "segment sum shifted": lambda p: p["curve_segments"][3].update(cum_r=999.0),
            "segment dropped": lambda p: p["curve_segments"].pop(),
            "witness not a record": lambda p: p.update(curve_witness=7),
        }
        for label, fn in mutations.items():
            with self.subTest(mutation=label):
                self.assertEqual(_classify(_mutated(fn)), "unavailable", label)

    def test_missing_witnesses_are_partial_not_ready(self):
        def strip(p):
            p.pop("curve_witness")
            p.pop("curve_segments")
        self.assertEqual(_classify(_mutated(strip)), "partial")
        # A short history needs no witnesses: layer 3 covers it fully.
        self.assertEqual(_classify(_mutated(strip, n=50)), "ready")


class CohortGradeRTests(unittest.TestCase):
    def test_cohort_grade_r_mutation_is_unavailable(self):
        def fn(p):
            cohort = p["grade_cohorts"][0]
            grade = next(iter(cohort["by_grade"]))
            cohort["by_grade"][grade]["total_r"] = 999.0
        self.assertEqual(_classify(_mutated(fn, n=4)), "unavailable")

    def test_multi_cohort_comparable_cross_sum(self):
        # Two comparable cohorts (different timeframes do not split
        # cohorts; use a second scoring cohort via method mix is
        # non-comparable by definition, so split by policy is also
        # non-comparable — the all-comparable multi-cohort case is
        # exercised through the single-cohort path above and the
        # honest 300-trade packet, whose cohort R sums to total_r.)
        packet = _packet(300)
        cohort = packet["grade_cohorts"][0]
        self.assertAlmostEqual(
            sum(g["total_r"] for g in cohort["by_grade"].values()),
            packet["total_r"], places=6)
        self.assertEqual(_classify(packet), "ready")


class RecentTradeRecordTests(unittest.TestCase):
    def _small(self, fn):
        packet = json.loads(json.dumps(_packet(4)))
        fn(packet["recent_trades"][0])
        return packet

    def test_record_mutations_are_unavailable(self):
        mutations = {
            "entry absurd": lambda t: t.update(entry=99999.0),
            "BUY tp below entry": lambda t: t.update(tp=99.5),
            "BUY sl above entry": lambda t: t.update(sl=100.5),
            "rr inconsistent": lambda t: t.update(rr=9.0),
            "confidence out of range": lambda t: t.update(confidence=101),
            "exit before fired": lambda t: t.update(exit_ts="2026-11-18T09:00"),
            "bad id": lambda t: t.update(id=-1),
            "method not a string": lambda t: t.update(method=7),
        }
        for label, fn in mutations.items():
            with self.subTest(mutation=label):
                self.assertEqual(_classify(self._small(fn)), "unavailable", label)

    def test_sell_record_sanity(self):
        trades = [_trade(1, "win", 2.0, direction="SELL", stop_loss=101.0,
                         take_profit=98.0),
                  _trade(2, "loss", -1.0, direction="SELL", stop_loss=101.0,
                         take_profit=98.0)]
        packet = db._analytics_from_trades(trades, PROFILE)
        packet["coverage"] = {"observed-crossing": 2}
        self.assertEqual(_classify(packet), "ready")
        packet["recent_trades"][0]["tp"] = 101.5  # SELL target above entry
        self.assertEqual(_classify(packet), "unavailable")

    def test_list_out_of_order_is_unavailable(self):
        # Distinct per-trade timestamps: the producer publishes
        # recent_trades newest-first, so an oldest-first list is a
        # contradictory packet even with every record sane.
        trades = [
            _trade(1, "win", 2.0, fired_at="2026-11-18T10:00:00",
                   exit_ts="2026-11-18T10:30:00"),
            _trade(2, "loss", -1.0, fired_at="2026-11-18T11:00:00",
                   exit_ts="2026-11-18T11:30:00"),
            _trade(3, "loss", -1.0, fired_at="2026-11-18T12:00:00",
                   exit_ts="2026-11-18T12:30:00"),
            _trade(4, "win", 1.5, fired_at="2026-11-18T13:00:00",
                   exit_ts="2026-11-18T13:30:00"),
        ]
        packet = db._analytics_from_trades(trades, PROFILE)
        packet["coverage"] = {"observed-crossing": 4}
        self.assertEqual(_classify(packet), "ready")
        packet["recent_trades"] = list(reversed(packet["recent_trades"]))
        self.assertEqual(_classify(packet), "unavailable")


class ResearchProfileTests(unittest.TestCase):
    def test_profile_mutations_are_unavailable(self):
        mutations = {
            "forged string": lambda p: p.update(research_profile="test"),
            "unknown status": lambda p: p.update(research_profile={"status": "FORGED"}),
            "verified bad digest": lambda p: p.update(research_profile={
                "status": "VERIFIED_CURRENT_PROCESS",
                "account_identity_sha256": "zz", "symbol": "XAUUSD"}),
            "verified no symbol": lambda p: p.update(research_profile={
                "status": "VERIFIED_CURRENT_PROCESS",
                "account_identity_sha256": "a" * 64, "symbol": ""}),
            "offline carrying digest": lambda p: p.update(research_profile={
                "status": "OFFLINE_UNBOUND", "legacy_adoption": False,
                "account_identity_sha256": "a" * 64}),
        }
        for label, fn in mutations.items():
            with self.subTest(mutation=label):
                self.assertEqual(_classify(_mutated(fn, n=4)), "unavailable", label)

    def test_verified_profile_is_ready(self):
        packet = _packet(4)
        packet["research_profile"] = {
            "status": "VERIFIED_CURRENT_PROCESS",
            "account_identity_sha256": "a" * 64, "symbol": "XAUUSDm",
            "dataset_id": "b" * 32, "legacy_adoption": False}
        self.assertEqual(_classify(packet), "ready")

    def test_absent_profile_is_legacy(self):
        packet = _packet(4)
        packet.pop("research_profile")
        self.assertEqual(_classify(packet), "ready")


class HeartbeatWarningBranchTests(unittest.TestCase):
    """The v2.5.139 heartbeat call in server.scanner_loop is wrapped
    in a degraded-warning branch (audit T6: never executed by the
    suite). A raising heartbeat_cycle must produce the rate-limited
    warning and must not stop the cycle publishing or committing."""

    def test_heartbeat_failure_warns_and_cycle_completes(self):
        frame = fixtures.WholeCycleIntegrationTests().frame
        nodes = [n for n in ast.parse((ROOT / "server.py").read_text()).body
                 if isinstance(n, ast.FunctionDef)
                 and n.name in {"scanner_loop", "_invalidate_live_state", "_publish_live_cycle"}]
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            stop = threading.Event()
            account = {"account_identity_sha256": "a" * 64}
            feed = SimpleNamespace(
                symbol="XAUUSDm", connect=lambda: True, disconnect=lambda: None,
                get_account=lambda: account,
                get_tick=lambda: {"bid": 100., "ask": 100.2, "mid": 100.1,
                                  "spread": .2, "time": datetime.now(timezone.utc),
                                  "symbol": "XAUUSDm"},
                get_ohlcv=lambda tf, **kw: frame(tf))
            warnings = []
            commits = []

            def bad_heartbeat(cid):
                raise RuntimeError("synthetic heartbeat failure")

            state = {"scan_count": 0}
            scope = {
                "MT5_AVAILABLE": True, "MT5Feed": lambda _: feed,
                "app_stop_event": SimpleNamespace(
                    is_set=stop.is_set, wait=lambda _: stop.set() or True),
                "AuditLogger": AuditLogger, "os": __import__("os"),
                "PROJECT_ROOT": Path(folder), "state_lock": threading.Lock(),
                "chart_store_lock": threading.Lock(), "state": state,
                "chart_store": {}, "datetime": datetime,
                "timezone": timezone.utc, "time": __import__("time"),
                "require_same_account": require_same_account,
                "require_fresh_tick": require_fresh_tick,
                "TIMEFRAMES": ["M5", "H1"], "BARS_TO_FETCH": 60,
                "BARS_FOR_CHART": 30, "MIN_BARS_REQUIRED": 50,
                "SCAN_INTERVAL": 1, "DB_AVAILABLE": True,
                "data_path": lambda name: Path(folder) / name,
                "scan_all": lambda *a: [], "evaluate_signal": evaluate_signal,
                "build_opportunity_radar": lambda *a, **kw: [],
                "state_change_events": lambda *a: ({}, []),
                "bind_research_profile": lambda *a, **kw: None,
                "begin_cycle": lambda: "hb-cycle-1",
                "save_all_signal": lambda *a: None,
                "save_tick": lambda *a, **kw: None,
                "_save_best_setups_to_db": lambda *a: None,
                "resolve_pending_via_ticks": lambda *a: None,
                "heartbeat_cycle": bad_heartbeat,
                "commit_cycle": lambda cid: commits.append(cid),
                "save_shared_export_snapshot": lambda *a, **kw: None,
            }
            fixtures.WholeCycleIntegrationTests().scope_packets(scope, folder)
            # scope_packets installs a no-op warn_rate_limited; replace
            # it AFTER, with the recorder under test.
            scope["warn_rate_limited"] = lambda key, msg: warnings.append((key, msg))
            run_nodes(nodes, scope, "server.py")
            scope["scanner_loop"]()
            self.assertTrue(state["connected"])
            self.assertIn("hb-cycle-1", commits)
            self.assertTrue(
                any(key == "server_cycle_heartbeat" for key, _ in warnings),
                f"heartbeat warning branch not taken: {warnings}")


if __name__ == "__main__":
    unittest.main()
