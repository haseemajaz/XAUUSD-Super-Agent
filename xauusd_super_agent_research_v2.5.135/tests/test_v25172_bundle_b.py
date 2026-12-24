"""v2.5.172 Bundle B — snapshot create file-valued dest guidance (audit L1).

snapshot_cli.py cmd_create() guards the name (v2.5.166 L1, v2.5.171
L3) and the library call (v2.5.165 L1, v2.5.167 L3), but the
pre-flight inventory runs outside any try: `dest.exists()` is true
when snapshots/<name> is a regular file, and `dest.iterdir()`
then raises a raw NotADirectoryError traceback, exit 1. Every
sibling shape is already clean — restore with a file-valued
snapshot refuses guided, list with snapshots/ as a file returns
{"snapshots": []} (v2.5.170 A), create with snapshots/ itself as a
file refuses with a guided OSError — so this is a one-line gap:
iterate only when the destination is a directory, and a
file-valued dest refuses with the same one-line
"Snapshot create refused: ..." shape, exit 1, nothing created.

The tests run the CLI as a subprocess, because the surface under
test is the process exit code and stdout/stderr.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="xauusd-v25172-b-"))


def _run_cli(*argv):
    return subprocess.run(
        [sys.executable, str(ROOT / "snapshot_cli.py"), *argv],
        cwd=ROOT, capture_output=True, text=True, timeout=180)


class SnapshotCreateFileDestTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(dir=TMP))

    def test_create_with_file_valued_dest_refuses_cleanly(self):
        # L1: snapshots/taken is a regular file; create --name taken
        # was a raw NotADirectoryError traceback from dest.iterdir()
        # in cmd_create's pre-flight inventory.
        (self.folder / "snapshots").mkdir()
        blocker = self.folder / "snapshots" / "taken"
        blocker.write_text("not a directory")
        proc = _run_cli("--data-dir", str(self.folder),
                        "create", "--name", "taken")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("Traceback", proc.stdout)
        self.assertIn("Snapshot create refused", proc.stderr)
        # Nothing created: the blocker is untouched, no manifest.
        self.assertEqual(blocker.read_text(), "not a directory")
        self.assertFalse((self.folder / "snapshots" / "taken"
                          / "manifest.json").exists())

    def test_create_with_nonempty_dir_dest_still_refuses_guided(self):
        # Guard: the sibling shape the library already refuses —
        # a non-empty directory dest must keep its guided refusal,
        # not gain a traceback or a silent overwrite.
        dest = self.folder / "snapshots" / "busy"
        dest.mkdir(parents=True)
        (dest / "stray.txt").write_text("someone else's file")
        proc = _run_cli("--data-dir", str(self.folder),
                        "create", "--name", "busy")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("Snapshot create refused", proc.stderr)
        self.assertEqual((dest / "stray.txt").read_text(),
                         "someone else's file")

    def test_healthy_create_still_works(self):
        # Guard: the iteration fix must not break the healthy path.
        # An empty data dir snapshots cleanly, exit 0.
        proc = _run_cli("--data-dir", str(self.folder),
                        "create", "--name", "fresh")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        manifest = json.loads(proc.stdout)
        self.assertEqual(manifest["name"], "fresh")
        self.assertTrue(
            (self.folder / "snapshots" / "fresh"
             / "manifest.json").exists())
