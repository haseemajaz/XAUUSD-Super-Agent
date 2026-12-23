"""v2.5.170 Bundle A — snapshot list degraded-input guidance (audit L1).

snapshot_cli.py cmd_list() guards the manifest read (v2.5.167 L4:
an unparseable manifest lists with unknown metadata) but the
directory iteration itself is unguarded: `if root.exists():` is
true when `snapshots/` is a *file*, and `root.iterdir()` then
raises a raw NotADirectoryError traceback, exit 1. The sibling
shapes are all clean — `create` with `snapshots/` as a file
refuses cleanly, `restore` says "No such snapshot", and `list`
with --data-dir a file returns {"snapshots": []} exit 0 — so this
is a one-line gap: iterate only when the root is a directory, and
a file-valued snapshots root lists as empty, matching the
missing-dir shape.

The tests run the CLI as a subprocess, because the surface under
test is the process exit code and stdout/stderr: a file-valued
snapshots root -> exit 0, {"snapshots": []}, no Traceback; a
healthy list still lists its snapshots.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="xauusd-v25170-a-"))


def _run_cli(*argv):
    return subprocess.run(
        [sys.executable, str(ROOT / "snapshot_cli.py"), *argv],
        cwd=ROOT, capture_output=True, text=True, timeout=180)


class SnapshotListFileRootTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(dir=TMP))

    def test_list_with_snapshots_as_a_file_returns_empty_list(self):
        # L1: snapshots/ as a file was a raw NotADirectoryError
        # traceback from root.iterdir(). The missing-dir shape
        # already returns {"snapshots": []} exit 0; a file-valued
        # root must do the same.
        (self.folder / "snapshots").write_text("not a directory")
        proc = _run_cli("--data-dir", str(self.folder), "list")
        self.assertEqual(proc.returncode, 0)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertEqual(json.loads(proc.stdout), {"snapshots": []})

    def test_list_with_data_dir_as_a_file_returns_empty_list(self):
        # Guard: the sibling shape the v2.5.169 audit verified —
        # --data-dir a file already returns {"snapshots": []}.
        blocker = self.folder / "blocker.txt"
        blocker.write_text("not a directory")
        proc = _run_cli("--data-dir", str(blocker), "list")
        self.assertEqual(proc.returncode, 0)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertEqual(json.loads(proc.stdout), {"snapshots": []})

    def test_healthy_list_still_lists_snapshots(self):
        # Guard: the iteration fix must not break the healthy path.
        # A snapshot dir with a manifest.json lists with its name.
        snap = self.folder / "snapshots" / "snap-1"
        snap.mkdir(parents=True)
        (snap / "manifest.json").write_text(json.dumps({
            "created_utc": "2026-12-23T00:00:00Z", "files": {}}))
        proc = _run_cli("--data-dir", str(self.folder), "list")
        self.assertEqual(proc.returncode, 0)
        self.assertNotIn("Traceback", proc.stderr)
        entries = json.loads(proc.stdout)["snapshots"]
        self.assertEqual([e["name"] for e in entries], ["snap-1"])


if __name__ == "__main__":
    unittest.main()
