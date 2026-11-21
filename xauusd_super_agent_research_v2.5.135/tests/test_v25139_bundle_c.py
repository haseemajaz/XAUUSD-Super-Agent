"""v2.5.139 Bundle C — backup a user can use.

The snapshot library gains a CLI surface (create/list/restore) whose
restore refuses while the runtime lease is held; the MT5 reconnect
path gains bounded exponential backoff (the audit's T8: a dead
terminal was retried every tick with fixed 2 s sleeps); backtest /
radar / DOCS aria coverage reaches a reasonable floor (V6).
"""
import argparse
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import database as db
import snapshot_cli
from runtime_lease import RuntimeLease

ROOT = Path(__file__).resolve().parents[1]
TMP = Path("/home/hatch/workspace/.tmp-v25139")
TMP.mkdir(parents=True, exist_ok=True)


def _args(**kw):
    base = {"data_dir": None, "name": None, "snapshot": None}
    base.update(kw)
    return argparse.Namespace(**base)


class SnapshotCliTests(unittest.TestCase):
    def _data_dir(self, folder):
        patchers = [patch.object(db, "DB_PATH", Path(folder) / "scanner.db"),
                    patch.object(db, "DATA_DIR", Path(folder))]
        for p in patchers:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in patchers])
        db.init_db()
        sid = db.save_setup({"name": "Fix", "direction": "BUY", "timeframe": "M5",
                             "entry": 100., "sl": 99., "tp": 102., "rr": 2.,
                             "confidence": 80, "grade": "B"})
        db.resolve_setup(sid, "win", 102., 2.)

    def test_create_list_restore_round_trip(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._data_dir(folder)
            created = snapshot_cli.cmd_create(_args(data_dir=folder, name="base"))
            self.assertEqual(created["name"], "base")
            listing = snapshot_cli.cmd_list(_args(data_dir=folder))
            self.assertEqual([s["name"] for s in listing["snapshots"]], ["base"])
            self.assertEqual(listing["snapshots"][0]["schema_version"], db.SCHEMA_VERSION)
            db.save_setup({"name": "Later", "direction": "BUY", "timeframe": "M5",
                           "entry": 100., "sl": 99., "tp": 102., "rr": 2.,
                           "confidence": 80, "grade": "B"})
            self.assertEqual(len(db.get_pending_setups()), 1)
            outcome = snapshot_cli.cmd_restore(_args(data_dir=folder, snapshot="base"))
            self.assertEqual(outcome["restored"], ["scanner.db"])
            self.assertEqual(db.get_pending_setups(), [])

    def test_restore_refused_while_lease_held(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._data_dir(folder)
            snapshot_cli.cmd_create(_args(data_dir=folder, name="base"))
            lease = RuntimeLease(Path(folder) / ".scanner_runtime.lock")
            lease.acquire()
            try:
                with self.assertRaises(SystemExit):
                    snapshot_cli.cmd_restore(_args(data_dir=folder, snapshot="base"))
            finally:
                lease.close()
            # After the owner stops, the same restore succeeds.
            outcome = snapshot_cli.cmd_restore(_args(data_dir=folder, snapshot="base"))
            self.assertEqual(outcome["restored"], ["scanner.db"])


def _feed_module():
    stub = SimpleNamespace(**{f'TIMEFRAME_{tf}': i for i, tf in enumerate(
        ('M1', 'M5', 'M15', 'M30', 'H1', 'H4', 'D1', 'W1'))})
    spec = importlib.util.spec_from_file_location(
        '_v25139_test_feed', ROOT / 'mt5_feed.py')
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {'MetaTrader5': stub}):
        spec.loader.exec_module(module)
    return module, stub


class Mt5BackoffTests(unittest.TestCase):
    def test_failed_connect_backs_off_exponentially_and_resets(self):
        module, stub = _feed_module()
        calls = {"init": 0}

        def failing_init():
            calls["init"] += 1
            return False

        stub.initialize = failing_init
        stub.last_error = lambda: (1, "no terminal")
        stub.shutdown = lambda: None
        clock = {"now": 1000.0}
        feed = module.MT5Feed(retries=3)
        with patch.object(module.time, "sleep", lambda *_: None), \
             patch.object(module.time, "monotonic", lambda: clock["now"]), \
             patch.object(module.random, "uniform", lambda a, b: 1.0):
            self.assertFalse(feed.connect())
            self.assertEqual(calls["init"], 3)
            self.assertEqual(feed._backoff_delay, 4.0)  # next step doubled
            # Cooldown: an immediate retry must not touch the terminal.
            self.assertFalse(feed.connect())
            self.assertEqual(calls["init"], 3)
            # After the 2 s step, attempts resume and the step doubles.
            clock["now"] += 2.5
            self.assertFalse(feed.connect())
            self.assertEqual(calls["init"], 6)
            self.assertEqual(feed._backoff_delay, 8.0)
            # Steps keep doubling to the 60 s cap, never beyond.
            for _ in range(6):
                clock["now"] += feed._backoff_delay + 1
                self.assertFalse(feed.connect())
            self.assertEqual(feed._backoff_delay, 60.0)
            # A successful connect resets the schedule.
            stub.initialize = lambda: True
            stub.terminal_info = lambda: SimpleNamespace(
                connected=True, company="Broker", build=1)
            stub.account_info = lambda: SimpleNamespace(login=0)
            stub.symbol_select = lambda *a: True
            stub.symbol_info_tick = lambda sym: SimpleNamespace(
                bid=100., ask=100.2, time=1700000000)
            clock["now"] += 61
            self.assertTrue(feed.connect())
            self.assertEqual(feed._backoff_delay, module.MT5Feed.BACKOFF_BASE_SECONDS)
            self.assertEqual(feed._backoff_until, 0.0)


class AriaFloorTests(unittest.TestCase):
    def _counts(self, name):
        text = (ROOT / name).read_text()
        return text, text.count("aria-"), text.count('role="')

    def test_backtest_aria_floor(self):
        text, aria, roles = self._counts("backtest.html")
        self.assertGreaterEqual(aria, 22)
        self.assertGreaterEqual(roles, 12)
        for canvas in ("eq-chart", "mc-chart", "type-chart", "strat-chart"):
            self.assertIn(f'id="{canvas}" role="img" aria-label=', text)
        self.assertIn('id="error-panel" role="alert"', text)
        self.assertIn('id="an-sample-badge" class="bt-sample-badge" role="status"', text)

    def test_radar_aria_floor(self):
        text, aria, roles = self._counts("radar.html")
        self.assertGreaterEqual(aria, 25)
        self.assertIn('class="live" role="status" aria-live="polite"', text)
        self.assertIn('aria-labelledby="radar-h-watchlist"', text)
        self.assertIn('aria-labelledby="radar-h-zones"', text)

    def test_docs_aria_floor_and_backup_guide(self):
        text, aria, roles = self._counts("DOCS.html")
        self.assertGreaterEqual(aria, 8)
        self.assertIn('aria-labelledby="h-backup"', text)
        self.assertIn("snapshot_cli.py", text)
        self.assertIn("newer", text)  # the schema version rule is documented

    def test_terminal_aria_not_regressed(self):
        text, aria, roles = self._counts("xau_terminal.html")
        self.assertGreaterEqual(aria, 98)


if __name__ == "__main__":
    unittest.main()
