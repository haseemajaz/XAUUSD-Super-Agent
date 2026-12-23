"""v2.5.171 Bundle C — snapshot name length guidance (audit L3).

_validate_snapshot_name (v2.5.166 L1) rejects separators, absolute
paths and "." / "..", but not length — and cmd_create calls
dest.exists() outside the guarded snapshot_data_dir try, while
cmd_restore calls _resolve_snapshot -> candidate.exists() unguarded
too. A 300-char --name raised OSError: [Errno 36] File name too long
from the unguarded Path.exists() call, exit 1, nothing created, on
both create and restore. A 255-byte name creates cleanly, so the
boundary is the filesystem's 255-byte filename limit.

The fix belongs in the validator: a name whose UTF-8 byte length
exceeds 255 is rejected with the same ValueError the separator
check raises, so create refuses through its existing one-line path.
Restore accepts "snapshot name or path", so a bare name goes
through the same validator before _resolve_snapshot, and a path
argument whose own resolve raises OSError is guided too.

The tests run snapshot_cli as a subprocess, because the surface
under test is the process exit code and stderr: over-long name ->
exit 1, clean refusal naming the limit, no Traceback, nothing
created; a 255-byte name still creates; restore by path still
works.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="xauusd-v25171-c-"))


def _run_cli(*argv):
    return subprocess.run(
        [sys.executable, str(ROOT / "snapshot_cli.py"), *argv],
        cwd=ROOT, capture_output=True, text=True, timeout=120)


class SnapshotNameLengthTests(unittest.TestCase):
    def _assert_clean_refusal(self, proc, marker):
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn(marker, proc.stderr)
        self.assertIn("255", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("Traceback", proc.stdout)

    def test_create_with_300_char_name_refuses_cleanly(self):
        # L3: create --name <300 x "a"> was a raw OSError
        # [Errno 36] traceback from the unguarded dest.exists().
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            proc = _run_cli("--data-dir", folder, "create",
                            "--name", "a" * 300)
            self._assert_clean_refusal(proc, "Snapshot create refused")
            self.assertFalse((Path(folder) / "snapshots").exists())

    def test_restore_with_300_char_name_refuses_cleanly(self):
        # L3: restore <300 x "b"> was a raw OSError [Errno 36]
        # traceback from candidate.exists() in _resolve_snapshot.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            proc = _run_cli("--data-dir", folder, "restore", "b" * 300)
            self._assert_clean_refusal(proc, "Restore refused")

    def test_name_over_255_bytes_in_utf8_refuses(self):
        # L3: the cap is a byte length, not a character count — 100
        # "€" (3 bytes each, 300 bytes) is refused even though it is
        # only 100 characters long.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            proc = _run_cli("--data-dir", folder, "create",
                            "--name", "€" * 100)
            self._assert_clean_refusal(proc, "Snapshot create refused")

    def test_255_byte_name_still_creates(self):
        # Guard: the boundary itself is unchanged — a 255-byte name
        # creates cleanly, exit 0.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            proc = _run_cli("--data-dir", folder, "create",
                            "--name", "c" * 255)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertTrue(
                (Path(folder) / "snapshots" / ("c" * 255)).is_dir())

    def test_restore_by_path_still_works(self):
        # Guard: restore accepts "snapshot name or path" — a path
        # argument must not be caught by the bare-name validation.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            created = _run_cli("--data-dir", folder, "create",
                               "--name", "base")
            self.assertEqual(created.returncode, 0,
                             created.stdout + created.stderr)
            snap = str(Path(folder) / "snapshots" / "base")
            proc = _run_cli("--data-dir", folder, "restore", snap)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)


if __name__ == "__main__":
    unittest.main()
