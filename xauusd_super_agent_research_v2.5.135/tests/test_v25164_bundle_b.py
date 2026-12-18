"""v2.5.164 Bundle B — CLI corrupt-input guidance (audit L2).

Two CLIs surfaced a raw traceback on corrupt input instead of
the project's own v2.5.141 recovery-guidance standard (already
used by scanner.py and server.py): ledger_cli on a garbage DB,
and snapshot_cli restore on a tampered snapshot (the refusal
itself was correct — hash verification, live DB untouched).
Both already exited 1 and left files byte-identical; only the
surface changes.

The tests run the CLIs as subprocesses, because the surface
under test is the process exit code and stderr: garbage DB /
tampered snapshot -> exit 1, no Traceback on stderr, file
byte-identical, and the guidance/refusal line present.
"""
import argparse
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import database as db
import snapshot_cli

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="xauusd-v25164-"))


def _args(**kw):
    base = {"data_dir": None, "name": None, "snapshot": None}
    base.update(kw)
    return argparse.Namespace(**base)


def _run_cli(script, *argv):
    return subprocess.run(
        [sys.executable, str(ROOT / script), *argv],
        cwd=ROOT, capture_output=True, text=True, timeout=120)


class LedgerCliCorruptDbTests(unittest.TestCase):
    def _garbage_db(self, folder):
        ledger = Path(folder) / "ledger.db"
        ledger.write_bytes(b"NOT A DATABASE - corrupt test bytes")
        return ledger

    def test_summary_on_garbage_db_prints_guidance_not_traceback(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            ledger = self._garbage_db(folder)
            before = ledger.read_bytes()
            proc = _run_cli("ledger_cli.py", "summary", "--db", str(ledger))
            self.assertEqual(proc.returncode, 1)
            self.assertIn("Database could not be opened", proc.stdout)
            self.assertIn("left untouched", proc.stdout)
            self.assertIn("pre_migration", proc.stdout)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertEqual(ledger.read_bytes(), before)

    def test_open_on_garbage_db_prints_guidance_not_traceback(self):
        # All four commands share the TradeLedger construction, so
        # the guidance path covers every command, not just summary.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            ledger = self._garbage_db(folder)
            before = ledger.read_bytes()
            proc = _run_cli("ledger_cli.py", "open", "--db", str(ledger))
            self.assertEqual(proc.returncode, 1)
            self.assertIn("Database could not be opened", proc.stdout)
            self.assertIn("left untouched", proc.stdout)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertEqual(ledger.read_bytes(), before)

    def test_summary_on_missing_db_still_honest_empty(self):
        # Guard: a missing DB still yields an honest empty summary,
        # exit 0 — the guidance path must not swallow that case.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            ledger = Path(folder) / "ledger.db"
            proc = _run_cli("ledger_cli.py", "summary", "--db", str(ledger))
            self.assertEqual(proc.returncode, 0)
            self.assertNotIn("Traceback", proc.stderr)


class SnapshotCliTamperedTests(unittest.TestCase):
    def _seeded_data_dir(self, folder):
        patchers = [patch.object(db, "DB_PATH", Path(folder) / "scanner.db"),
                    patch.object(db, "DATA_DIR", Path(folder))]
        for p in patchers:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in patchers])
        db.init_db()
        db.save_setup({"name": "Fix", "direction": "BUY", "timeframe": "M5",
                       "entry": 100., "sl": 99., "tp": 102., "rr": 2.,
                       "confidence": 80, "grade": "B"})

    def test_restore_tampered_snapshot_refuses_cleanly(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seeded_data_dir(folder)
            snapshot_cli.cmd_create(_args(data_dir=folder, name="base"))
            snap = Path(folder) / "snapshots" / "base"
            snap_db = snap / "scanner.db"
            snap_db.write_bytes(snap_db.read_bytes() + b"X")
            live = Path(folder) / "scanner.db"
            before = live.read_bytes()
            proc = _run_cli("snapshot_cli.py", "--data-dir", folder,
                            "restore", str(snap))
            self.assertEqual(proc.returncode, 1)
            self.assertIn("Restore refused", proc.stderr)
            self.assertIn("failed hash verification", proc.stderr)
            self.assertIn("left untouched", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertEqual(live.read_bytes(), before)

    def test_restore_missing_snapshot_still_clean_refusal(self):
        # Guard: the pre-existing clean refusal is unchanged.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            proc = _run_cli("snapshot_cli.py", "--data-dir", folder,
                            "restore", "nope-1234")
            self.assertEqual(proc.returncode, 1)
            self.assertIn("No such snapshot", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)


if __name__ == "__main__":
    unittest.main()
