"""v2.5.166 Bundle A — snapshot name + manifest filename validation (audit L1, L2).

Two holes in the snapshot surface, both live-reproduced in the audit:

- L1: cmd_create uses --name as a raw path component with no
  validation, so "../evil-snap" lands outside snapshots/ (in the data
  dir itself) and an absolute name lands anywhere on disk. The
  snapshot is then invisible to list/restore, so the operator believes
  they hold a snapshot they cannot restore.
- L2: _verify_manifest validates manifest shape (v2.5.165) but not
  manifest filenames, so a hand-crafted manifest naming
  "../../escape.txt" passes the hash check and restore_data_dir
  fails at the staged temp write with a raw FileNotFoundError
  traceback. It fails closed (nothing written outside), so the
  defect is the traceback, not a write.

The tests run the CLI as a subprocess, because the surface under
test is the process exit code and stderr: unsafe input -> exit 1,
no Traceback on stderr, nothing created or written outside the
snapshots/ directory, live data byte-identical.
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
TMP = Path(tempfile.mkdtemp(prefix="xauusd-v25166-"))


def _args(**kw):
    base = {"data_dir": None, "name": None, "snapshot": None}
    base.update(kw)
    return argparse.Namespace(**base)


def _run_cli(script, *argv):
    return subprocess.run(
        [sys.executable, str(ROOT / script), *argv],
        cwd=ROOT, capture_output=True, text=True, timeout=120)


class SnapshotNameValidationTests(unittest.TestCase):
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

    def test_create_dotdot_name_refuses_cleanly(self):
        # L1: "../evil-snap" used to create data/evil-snap, outside
        # snapshots/ — exit 0, no complaint.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seeded_data_dir(folder)
            proc = _run_cli("snapshot_cli.py", "--data-dir", folder,
                            "create", "--name", "../evil-snap")
            self.assertEqual(proc.returncode, 1)
            self.assertIn("Snapshot create refused", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertFalse((Path(folder) / "evil-snap").exists())
            self.assertFalse(
                (Path(folder) / "snapshots" / "evil-snap").exists())

    def test_create_absolute_name_refuses_cleanly(self):
        # L1: an absolute --name used to write the snapshot there.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seeded_data_dir(folder)
            target = TMP / "abs-snap"
            proc = _run_cli("snapshot_cli.py", "--data-dir", folder,
                            "create", "--name", str(target))
            self.assertEqual(proc.returncode, 1)
            self.assertIn("Snapshot create refused", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertFalse(target.exists())

    def test_create_nested_name_refuses_cleanly(self):
        # L1: "a/b" used to nest inside snapshots/ instead of being
        # refused — a plausible intent ("backups/dec-20") that
        # silently mislands.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seeded_data_dir(folder)
            proc = _run_cli("snapshot_cli.py", "--data-dir", folder,
                            "create", "--name", "a/b")
            self.assertEqual(proc.returncode, 1)
            self.assertIn("Snapshot create refused", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertFalse((Path(folder) / "snapshots" / "a").exists())

    def test_create_backslash_name_refuses_cleanly(self):
        # L1, Windows shape: a backslash is a separator on the
        # platform the snapshots are restored on.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seeded_data_dir(folder)
            proc = _run_cli("snapshot_cli.py", "--data-dir", folder,
                            "create", "--name", "a\\b")
            self.assertEqual(proc.returncode, 1)
            self.assertIn("Snapshot create refused", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertFalse(
                (Path(folder) / "snapshots" / "a\\b").exists())

    def test_create_dot_name_refuses_cleanly(self):
        # L1: "." / ".." are not names at all.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seeded_data_dir(folder)
            for name in (".", ".."):
                proc = _run_cli("snapshot_cli.py", "--data-dir", folder,
                                "create", "--name", name)
                self.assertEqual(proc.returncode, 1)
                self.assertIn("Snapshot create refused", proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)

    def test_create_plain_name_still_works(self):
        # Guard: validation must not break the normal path.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seeded_data_dir(folder)
            proc = _run_cli("snapshot_cli.py", "--data-dir", folder,
                            "create", "--name", "good")
            self.assertEqual(proc.returncode, 0)
            self.assertNotIn("Traceback", proc.stderr)
            snap = Path(folder) / "snapshots" / "good"
            self.assertTrue((snap / "manifest.json").exists())
            self.assertTrue((snap / "scanner.db").exists())


class SnapshotManifestFilenameTests(unittest.TestCase):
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

    def _rewrite_manifest(self, snap, files):
        manifest = json.loads((snap / "manifest.json").read_text())
        manifest["files"] = files
        (snap / "manifest.json").write_text(json.dumps(manifest))

    def test_restore_traversal_manifest_refuses_cleanly(self):
        # L2: "../../escape.txt" with a matching hash passed
        # _verify_manifest and tracebacked at the staged temp write.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seeded_data_dir(folder)
            snap = self._base_snapshot(folder)
            escape = Path(folder) / "escape.txt"
            escape.write_bytes(b"escape payload")
            self._rewrite_manifest(snap, {"../../escape.txt": hashlib.sha256(
                escape.read_bytes()).hexdigest()})
            live = Path(folder) / "scanner.db"
            before = live.read_bytes()
            proc = _run_cli("snapshot_cli.py", "--data-dir", folder,
                            "restore", str(snap))
            self.assertEqual(proc.returncode, 1)
            self.assertIn("Restore refused", proc.stderr)
            self.assertIn("unsafe", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertEqual(live.read_bytes(), before)
            self.assertEqual(escape.read_bytes(), b"escape payload")

    def test_restore_absolute_manifest_filename_refuses_cleanly(self):
        # L2, the absolute shape: the file exists at the absolute
        # path and its hash matches, so only filename validation
        # stops it.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seeded_data_dir(folder)
            snap = self._base_snapshot(folder)
            escape = TMP / "abs-escape.txt"
            escape.write_bytes(b"escape payload")
            self._rewrite_manifest(snap, {str(escape): hashlib.sha256(
                escape.read_bytes()).hexdigest()})
            live = Path(folder) / "scanner.db"
            before = live.read_bytes()
            proc = _run_cli("snapshot_cli.py", "--data-dir", folder,
                            "restore", str(snap))
            self.assertEqual(proc.returncode, 1)
            self.assertIn("Restore refused", proc.stderr)
            self.assertIn("unsafe", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertEqual(live.read_bytes(), before)

    def test_restore_nested_manifest_filename_refuses_cleanly(self):
        # L2, the nested shape: "a/b" exists under the snapshot dir
        # with a matching hash, but is not a flat snapshot filename.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seeded_data_dir(folder)
            snap = self._base_snapshot(folder)
            nested = snap / "a" / "b"
            nested.parent.mkdir(parents=True)
            nested.write_bytes(b"nested payload")
            self._rewrite_manifest(snap, {"a/b": hashlib.sha256(
                nested.read_bytes()).hexdigest()})
            live = Path(folder) / "scanner.db"
            before = live.read_bytes()
            proc = _run_cli("snapshot_cli.py", "--data-dir", folder,
                            "restore", str(snap))
            self.assertEqual(proc.returncode, 1)
            self.assertIn("Restore refused", proc.stderr)
            self.assertIn("unsafe", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertEqual(live.read_bytes(), before)

    def test_restore_healthy_snapshot_still_works(self):
        # Guard: filename validation must not break a normal restore.
        # The restored file need not be byte-identical to the live
        # one (the SQLite backup copy carries its own header change
        # counter), so compare content, not bytes.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seeded_data_dir(folder)
            snap = self._base_snapshot(folder)
            live = Path(folder) / "scanner.db"
            proc = _run_cli("snapshot_cli.py", "--data-dir", folder,
                            "restore", str(snap))
            self.assertEqual(proc.returncode, 0)
            self.assertNotIn("Traceback", proc.stderr)
            import sqlite3
            with sqlite3.connect(str(live)) as conn:
                rows = conn.execute(
                    "SELECT name FROM setups").fetchall()
            self.assertEqual(rows, [("Fix",)])


if __name__ == "__main__":
    unittest.main()
