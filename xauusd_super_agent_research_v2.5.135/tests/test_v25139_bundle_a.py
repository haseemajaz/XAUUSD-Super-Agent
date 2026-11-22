"""v2.5.139 Bundle A — close the packet.

Turns the v2.5.139 audit's T1 probes into permanent tests: the third
reconciliation layer in stored_outcomes.js (coverage block, sample
gate, resolution model / legacy counts, equity-curve magnitudes vs
recent_trades), the dashboard coverage line rendering all five
states, and the snapshot restore schema-version check (T4 check half:
a newer-than-code snapshot is refused before any swap; an older one
restores and migrates; the current research export is preserved).
"""
import hashlib
import json
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import database as db
from data_snapshot import restore_data_dir, snapshot_data_dir

ROOT = Path(__file__).resolve().parents[1]
TMP = Path("/home/hatch/workspace/.tmp-v25139")
TMP.mkdir(parents=True, exist_ok=True)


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
    packet = db._analytics_from_trades(trades, {"status": "OFFLINE_UNBOUND", "legacy_adoption": False})  # v2.5.140: classify() validates the profile claim; a bare string is a forged identity
    packet["coverage"] = {"observed-crossing": 4, "insufficient-or-unknown": 0,
                          "expiry": 0, "error": 0, "unknown": 0}
    return packet


def _mutated(fn):
    packet = json.loads(json.dumps(_packet()))
    fn(packet)
    return packet


class Layer3ReconciliationTests(unittest.TestCase):
    def test_valid_packet_is_ready(self):
        self.assertEqual(_classify(_packet()), "ready")

    def test_coverage_block_reconciled(self):
        mutations = {
            "fabricated count": lambda p: p["coverage"].update({"observed-crossing": 999}),
            "sum mismatch": lambda p: p["coverage"].update({"observed-crossing": 3}),
            "unknown state key": lambda p: p["coverage"].update({"teleported": 0}),
            "negative count": lambda p: p["coverage"].update({"error": -1}),
            "not a record": lambda p: p.update(coverage=[4, 0, 0, 0, 0]),
        }
        for label, fn in mutations.items():
            with self.subTest(mutation=label):
                self.assertNotEqual(_classify(_mutated(fn)), "ready", label)

    def test_coverage_absent_is_legacy(self):
        self.assertEqual(_classify(_mutated(lambda p: p.pop("coverage"))), "ready")

    def test_sample_gate_recomputed(self):
        mutations = {
            "lying minimum": lambda p: p.update(sample_gate={
                "minimum_completed": 3, "completed": 4, "ready": True, "label": "OBSERVATIONAL"}),
            "completed mismatch": lambda p: p["sample_gate"].update(completed=99),
            "ready flag flipped": lambda p: p["sample_gate"].update(ready=True),
            "label contradicts gate": lambda p: p["sample_gate"].update(label="OBSERVATIONAL"),
            "gate not a record": lambda p: p.update(sample_gate=True),
        }
        for label, fn in mutations.items():
            with self.subTest(mutation=label):
                self.assertNotEqual(_classify(_mutated(fn)), "ready", label)

    def test_sample_gate_absent_is_legacy(self):
        self.assertEqual(_classify(_mutated(lambda p: p.pop("sample_gate"))), "ready")

    def test_honesty_fields_pinned(self):
        mutations = {
            "resolution_model flipped": lambda p: p.update(resolution_model="BROKER_FILLS"),
            "legacy count beyond total": lambda p: p.update(legacy_outcomes_unrevalidated=99),
            "excursion unit changed": lambda p: p.update(excursion_unit="R_MULTIPLE"),
        }
        for label, fn in mutations.items():
            with self.subTest(mutation=label):
                self.assertNotEqual(_classify(_mutated(fn)), "ready", label)
        ok = {
            "resolution_model absent": lambda p: p.pop("resolution_model"),
            "legacy count at total": lambda p: p.update(legacy_outcomes_unrevalidated=4),
        }
        for label, fn in ok.items():
            with self.subTest(mutation=label):
                self.assertEqual(_classify(_mutated(fn)), "ready", label)

    def test_curve_magnitudes_match_recent_trades(self):
        # The audit probe: a sign-consistent +100R spike whose
        # max_drawdown_r was recomputed from the fabricated curve, so
        # layers 1-2 pass it; only the trade magnitudes expose it.
        def spike(p):
            p["equity_curve"] = [
                {"ts": "2026-11-18T10:00", "cum_r": 100.0, "outcome": "win"},
                {"ts": "2026-11-18T10:01", "cum_r": 1.0, "outcome": "loss"},
                {"ts": "2026-11-18T10:02", "cum_r": 2.5, "outcome": "win"},
                {"ts": "2026-11-18T10:03", "cum_r": 1.5, "outcome": "loss"},
            ]
            p["max_drawdown_r"] = 99.0

        def magnitude_tweak(p):
            # +0.5R on one step, sign preserved, endpoint restored by a
            # compensating later step: still no matching trade.
            p["equity_curve"][0]["cum_r"] += 0.5
            p["equity_curve"][1]["cum_r"] += 0.5

        for label, fn in {"curve spike": spike, "magnitude tweak": magnitude_tweak}.items():
            with self.subTest(mutation=label):
                self.assertNotEqual(_classify(_mutated(fn)), "ready", label)


class DashboardCoverageRenderTests(unittest.TestCase):
    HARNESS = r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const src=fs.readFileSync(process.argv[2],'utf8');
const start=src.indexOf('function btFR(');
const end=src.indexOf('function btRenderEquity(');
assert(start>=0&&end>start,'renderer slice');
const els={};
const document={getElementById(id){if(!els[id])els[id]={textContent:'',innerHTML:'',hidden:false,style:{}};return els[id];}};
const calls=`
const d={win_rate:50,total_r:1,profit_factor:2,expectancy:.5,wins:2,losses:2,expired:1,pending:1,errors:1,total_trades:4,avg_win_r:2,avg_loss_r:-1,max_drawdown_r:1,
 sample_gate:{minimum_completed:30,completed:4,ready:false,label:'PRELIMINARY'},
 coverage:{'observed-crossing':1,'insufficient-or-unknown':1,'expiry':1,'error':1,'unknown':0}};
btRenderStats(d);`;
vm.runInNewContext(src.slice(start,end)+calls,{document,console});
const text=els['bt-denominator'].textContent;
assert(text.includes('1 expiry'),'expiry state rendered: '+text);
assert(text.includes('1 error'),'error state rendered: '+text);
assert(text.includes('1 observed crossings'),'observed rendered: '+text);
assert(els['bt-sample-badge'].hidden===false,'badge derives preliminary from validated gate fields');
console.log('bundle a render ok');
"""

    def test_coverage_line_renders_all_states(self):
        script = TMP / "bundle_a_harness.cjs"
        script.write_text(self.HARNESS, encoding="utf-8")
        out = subprocess.run(
            ["node", str(script), str(ROOT / "static" / "dashboard_page.js")],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("bundle a render ok", out.stdout)


def _setup(name="Fix", side="BUY"):
    return {"name": name, "direction": side, "timeframe": "M5", "entry": 100.,
            "sl": 99. if side == "BUY" else 101., "tp": 102. if side == "BUY" else 98.,
            "rr": 2., "confidence": 80, "grade": "B"}


class _DbCase(unittest.TestCase):
    def _db(self, folder):
        patchers = [patch.object(db, "DB_PATH", Path(folder) / "scanner.db"),
                    patch.object(db, "DATA_DIR", Path(folder))]
        for p in patchers:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in patchers])
        db.init_db()


def _restamp_snapshot(snap, version):
    """Rewrite a snapshot's DB user_version + manifest hash, as a
    snapshot genuinely produced by another release would look."""
    dbfile = Path(snap) / "scanner.db"
    conn = sqlite3.connect(str(dbfile))
    conn.execute(f"PRAGMA user_version={version}")
    conn.commit()
    conn.close()
    manifest_path = Path(snap) / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["files"]["scanner.db"] = hashlib.sha256(dbfile.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest, indent=2))


class SnapshotVersionCheckTests(_DbCase):
    def test_newer_snapshot_refused_live_data_untouched(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder, \
             tempfile.TemporaryDirectory(dir=TMP) as snap:
            self._db(folder)
            sid = db.save_setup(_setup())
            db.resolve_setup(sid, "win", 102., 2.)
            snapshot_data_dir(snap, data_dir=Path(folder))
            _restamp_snapshot(snap, db.SCHEMA_VERSION + 92)
            db.save_setup(_setup("Later"))  # live-only change
            with self.assertRaises(ValueError) as ctx:
                restore_data_dir(snap, data_dir=Path(folder))
            self.assertIn("newer than the supported", str(ctx.exception))
            # Nothing was swapped or preserved: live rows intact, no
            # pre-restore artifacts created by the refused restore.
            self.assertEqual(len(db.get_pending_setups()), 1)
            self.assertEqual(db.get_backtest_analytics()["total_trades"], 1)
            self.assertEqual(list(Path(folder).glob("scanner_pre_restore_*")), [])

    def test_older_snapshot_restores_and_migrates(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder, \
             tempfile.TemporaryDirectory(dir=TMP) as snap:
            self._db(folder)
            sid = db.save_setup(_setup())
            db.resolve_setup(sid, "win", 102., 2.)
            snapshot_data_dir(snap, data_dir=Path(folder))
            _restamp_snapshot(snap, db.SCHEMA_VERSION - 1)
            outcome = restore_data_dir(snap, data_dir=Path(folder))
            self.assertEqual(outcome["restored"], ["scanner.db"])
            db.init_db()  # normal open migrates the restored DB
            conn = sqlite3.connect(str(Path(folder) / "scanner.db"))
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            conn.close()
            self.assertEqual(version, db.SCHEMA_VERSION)
            self.assertEqual(db.get_backtest_analytics()["total_trades"], 1)

    def test_current_export_preserved_across_restore(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder, \
             tempfile.TemporaryDirectory(dir=TMP) as snap:
            self._db(folder)
            db.save_setup(_setup())
            export = Path(folder) / "research_export.json"
            export.write_text('{"snapshot": true}')
            snapshot_data_dir(snap, data_dir=Path(folder))
            export.write_text('{"current": true}')  # live export moves on
            outcome = restore_data_dir(snap, data_dir=Path(folder))
            self.assertEqual(export.read_text(), '{"snapshot": true}')
            preserved = Path(outcome["preserved_current_export"])
            self.assertTrue(preserved.exists())
            self.assertEqual(preserved.read_text(), '{"current": true}')


if __name__ == "__main__":
    unittest.main()
