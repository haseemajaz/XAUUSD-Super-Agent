"""v2.5.173 Bundle C — snapshot restore manifest read guidance
(audit L3).

cmd_restore() (snapshot_cli.py) catches only ValueError from
restore_data_dir, but _verify_manifest() (data_snapshot.py) reads
files without guarding OSError: the manifest read and the per-file
hash open both assume a regular file. A hand-crafted or
operator-damaged snapshot whose manifest names a directory — or
whose manifest.json itself is a directory — escapes as a raw
IsADirectoryError traceback, exit 1, live data untouched. Sibling
shapes are clean: a manifest listing a non-string hash (int)
refuses guided ("Snapshot file failed hash verification"), a
manifest listing a missing file refuses guided ("Snapshot is
missing scanner.db"), create with a directory/garbage DB refuses
guided, list with a directory DB exits 0. The fix catches OSError
in _verify_manifest into the library's ValueError refusal
contract — the same contract _backup_db and _db_schema_version
already keep — so cmd_restore guides it ("Restore refused: ...",
exit 1) and any future caller of restore_data_dir is protected
too.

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
TMP = Path(tempfile.mkdtemp(prefix="xauusd-v25173-c-"))


def _run_cli(*argv):
    return subprocess.run(
        [sys.executable, str(ROOT / "snapshot_cli.py"), *argv],
        cwd=ROOT, capture_output=True, text=True, timeout=180)


def _manifest(files):
    return {"format": "xauusd-data-snapshot-v1",
            "created_utc": "2026-12-26T00:00:00+00:00",
            "files": files}


class SnapshotRestoreDirectoryTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(dir=TMP))
        (self.folder / "snapshots").mkdir()

    def _snap(self, name):
        path = self.folder / "snapshots" / name
        path.mkdir()
        return path

    def test_restore_with_directory_as_listed_file_refuses_cleanly(self):
        # L3: manifest lists scanner.db with a matching hash, but
        # scanner.db is a directory — _sha256's open() raised a
        # raw IsADirectoryError traceback from _verify_manifest.
        snap = self._snap("dirfile")
        (snap / "scanner.db").mkdir()
        (snap / "manifest.json").write_text(
            json.dumps(_manifest({"scanner.db": "00"})))
        proc = _run_cli("--data-dir", str(self.folder),
                        "restore", "dirfile")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("Traceback", proc.stdout)
        self.assertIn("Restore refused", proc.stderr)
        self.assertIn("scanner.db", proc.stderr)
        # Live data untouched: only the runtime lease file the
        # CLI itself creates and snapshots/ — no database, no
        # pre-restore copy, no staged file.
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()),
                         [".scanner_runtime.lock", "snapshots"])

    def test_restore_with_directory_as_manifest_refuses_cleanly(self):
        # L3: manifest.json itself is a directory — the manifest
        # read raised a raw IsADirectoryError traceback.
        snap = self._snap("dirmfst")
        (snap / "manifest.json").mkdir()
        proc = _run_cli("--data-dir", str(self.folder),
                        "restore", "dirmfst")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("Restore refused", proc.stderr)
        self.assertIn("manifest.json", proc.stderr)
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()),
                         [".scanner_runtime.lock", "snapshots"])

    def test_restore_with_int_hash_still_refuses_guided(self):
        # Guard: the sibling shape — a manifest listing a
        # non-string hash must keep its guided refusal.
        snap = self._snap("inthash")
        (snap / "scanner.db").write_bytes(b"not a database")
        (snap / "manifest.json").write_text(
            json.dumps(_manifest({"scanner.db": 42})))
        proc = _run_cli("--data-dir", str(self.folder),
                        "restore", "inthash")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("Restore refused", proc.stderr)

    def test_restore_with_missing_file_still_refuses_guided(self):
        # Guard: a manifest listing a missing file must keep its
        # guided "Snapshot is missing ..." refusal.
        snap = self._snap("missing")
        (snap / "manifest.json").write_text(
            json.dumps(_manifest({"scanner.db": "00"})))
        proc = _run_cli("--data-dir", str(self.folder),
                        "restore", "missing")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("Restore refused", proc.stderr)
        self.assertIn("Snapshot is missing scanner.db", proc.stderr)

    def test_healthy_restore_still_works(self):
        # Guard: the OSError guard must not break the healthy path.
        # Build a real snapshot from an empty data dir, then
        # restore it into a second data dir.
        src = Path(tempfile.mkdtemp(dir=TMP))
        proc = _run_cli("--data-dir", str(src), "create",
                        "--name", "fresh")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        dest = Path(tempfile.mkdtemp(dir=TMP))
        proc = _run_cli("--data-dir", str(dest), "restore",
                        str(src / "snapshots" / "fresh"))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual(result["restored"], [])
