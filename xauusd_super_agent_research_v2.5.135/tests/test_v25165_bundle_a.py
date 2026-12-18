"""v2.5.165 Bundle A — snapshot_cli corrupt-input guidance, all shapes (audit L1).

The v2.5.164 Bundle B fix catches only ValueError from restore_data_dir
in cmd_restore. Three further corrupt-input shapes escaped that catch
and printed a raw traceback — all live-reproduced in the audit, all
failing closed (exit 1, live data untouched), which is why this is a
Low, not a Medium. The fix: _verify_manifest validates manifest shape
and raises ValueError; _db_schema_version and _backup_db convert
sqlite3.DatabaseError into the library's ValueError refusal; cmd_create
prints a one-line refusal and removes the partial snapshot dir.

The tests run the CLI as a subprocess, because the surface under test
is the process exit code and stderr: corrupt input -> exit 1, no
Traceback on stderr, live data byte-identical, and (shape 3) no
snapshot dir left behind.
"""
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import database as db
import snapshot_cli

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="xauusd-v25165-"))


def _args(**kw):
    base = {"data_dir": None, "name": None, "snapshot": None}
    base.update(kw)
    return argparse.Namespace(**base)


def _run_cli(script, *argv):
    return subprocess.run(
        [sys.executable, str(ROOT / script), *argv],
        cwd=ROOT, capture_output=True, text=True, timeout=120)


class SnapshotCliCorruptInputTests(unittest.TestCase):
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

    def _base_snapshot(self, folder):
        snapshot_cli.cmd_create(_args(data_dir=folder, name="base"))
        return Path(folder) / "snapshots" / "base"

    def test_restore_malformed_manifest_files_list_refuses_cleanly(self):
        # Shape 1: "files" a list instead of a dict — was a raw
        # AttributeError in _verify_manifest.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seeded_data_dir(folder)
            snap = self._base_snapshot(folder)
            manifest = json.loads((snap / "manifest.json").read_text())
            manifest["files"] = ["scanner.db"]
            (snap / "manifest.json").write_text(json.dumps(manifest))
            live = Path(folder) / "scanner.db"
            before = live.read_bytes()
            proc = _run_cli("snapshot_cli.py", "--data-dir", folder,
                            "restore", str(snap))
            self.assertEqual(proc.returncode, 1)
            self.assertIn("Restore refused", proc.stderr)
            self.assertIn("malformed", proc.stderr)
            self.assertIn("left untouched", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertEqual(live.read_bytes(), before)

    def test_restore_non_dict_manifest_refuses_cleanly(self):
        # Same hole, the other shape: the manifest itself a JSON
        # list — was a raw AttributeError on manifest.get.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seeded_data_dir(folder)
            snap = self._base_snapshot(folder)
            (snap / "manifest.json").write_text(json.dumps(["scanner.db"]))
            live = Path(folder) / "scanner.db"
            before = live.read_bytes()
            proc = _run_cli("snapshot_cli.py", "--data-dir", folder,
                            "restore", str(snap))
            self.assertEqual(proc.returncode, 1)
            self.assertIn("Restore refused", proc.stderr)
            self.assertIn("malformed", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertEqual(live.read_bytes(), before)

    def test_restore_rehashed_corrupt_db_refuses_cleanly(self):
        # Shape 2: snapshot DB corrupt but the manifest hash updated
        # to match — the hash check passes by construction, so the
        # corrupt file reached _db_schema_version unguarded.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seeded_data_dir(folder)
            snap = self._base_snapshot(folder)
            snap_db = snap / "scanner.db"
            snap_db.write_bytes(b"NOT A DATABASE - corrupt test bytes")
            manifest = json.loads((snap / "manifest.json").read_text())
            manifest["files"]["scanner.db"] = hashlib.sha256(
                snap_db.read_bytes()).hexdigest()
            (snap / "manifest.json").write_text(json.dumps(manifest))
            live = Path(folder) / "scanner.db"
            before = live.read_bytes()
            proc = _run_cli("snapshot_cli.py", "--data-dir", folder,
                            "restore", str(snap))
            self.assertEqual(proc.returncode, 1)
            self.assertIn("Restore refused", proc.stderr)
            self.assertIn("could not be read", proc.stderr)
            self.assertIn("left untouched", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertEqual(live.read_bytes(), before)

    def test_create_on_corrupt_db_refuses_cleanly_and_leaves_no_dir(self):
        # Shape 3: create on a data dir with a corrupt scanner.db —
        # was a raw DatabaseError in _backup_db, leaving a partial
        # snapshot dir behind.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seeded_data_dir(folder)
            live = Path(folder) / "scanner.db"
            live.write_bytes(b"NOT A DATABASE - corrupt test bytes")
            before = live.read_bytes()
            proc = _run_cli("snapshot_cli.py", "--data-dir", folder,
                            "create", "--name", "bad")
            self.assertEqual(proc.returncode, 1)
            self.assertIn("Snapshot create refused", proc.stderr)
            self.assertIn("could not be read", proc.stderr)
            self.assertIn("left untouched", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertEqual(live.read_bytes(), before)
            self.assertFalse((Path(folder) / "snapshots" / "bad").exists())

    def test_create_on_healthy_db_still_works(self):
        # Guard: the cmd_create try/except must not swallow success.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seeded_data_dir(folder)
            proc = _run_cli("snapshot_cli.py", "--data-dir", folder,
                            "create", "--name", "good")
            self.assertEqual(proc.returncode, 0)
            self.assertNotIn("Traceback", proc.stderr)
            snap = Path(folder) / "snapshots" / "good"
            self.assertTrue((snap / "manifest.json").exists())
            self.assertTrue((snap / "scanner.db").exists())

    def test_list_with_corrupt_snapshot_db_does_not_traceback(self):
        # Consequential guard: _db_schema_version now raises
        # ValueError for a corrupt snapshot DB, and cmd_list calls
        # it — list must report an unknown version, not traceback.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seeded_data_dir(folder)
            snap = self._base_snapshot(folder)
            (snap / "scanner.db").write_bytes(
                b"NOT A DATABASE - corrupt test bytes")
            proc = _run_cli("snapshot_cli.py", "--data-dir", folder, "list")
            self.assertEqual(proc.returncode, 0)
            self.assertNotIn("Traceback", proc.stderr)
            listed = json.loads(proc.stdout)
            self.assertEqual(len(listed["snapshots"]), 1)
            self.assertIsNone(listed["snapshots"][0]["schema_version"])


if __name__ == "__main__":
    unittest.main()
