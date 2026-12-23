"""v2.5.170 Bundle B — build_release --output write guidance (audit L2).

build_release.py main() resolves the output path and opens the zip
with no guard at all — the ZipFile constructor is the first write,
so --output under an existing file (NotADirectoryError), with a
missing parent (FileNotFoundError), or pointing at an existing
directory (IsADirectoryError) all printed a raw traceback, exit 1,
nothing written. This is the release-packaging step itself, and
the last --output-style writer in the CLI surface still missing
the guard: every other CLI --output write is now inside an
OSError catch. The fix catches OSError around the zip write and
prints a clean one-line refusal naming the output path, exit 1 —
the same `build: cannot write <path>: <exc>` shape the other
writers use (`tick_replay: cannot write ...`, `demo_report:
cannot write ...`). The parent is deliberately NOT created first:
an unwritable output path refuses cleanly in all three shapes
instead of silently creating directories on a mistyped path.

The tests run the builder as a subprocess with --skip-tests
--skip-lint (the gate itself is proven by the full suite), because
the surface under test is the process exit code and stderr: an
unwritable output -> exit 1, no Traceback on stderr, one clean
line naming the output path, and no output file written; a healthy
build still writes a valid zip.
"""
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="xauusd-v25170-b-"))


def _run_build(*argv):
    return subprocess.run(
        [sys.executable, str(ROOT / "build_release.py"),
         "--skip-tests", "--skip-lint", *argv],
        cwd=ROOT, capture_output=True, text=True, timeout=300)


class BuildReleaseOutputWriteTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(dir=TMP))
        self.output = self.folder / "x.zip"

    def _assert_clean_refusal(self, proc, output):
        self.assertEqual(proc.returncode, 1)
        self.assertIn("build: cannot write", proc.stderr)
        self.assertIn(str(output), proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertFalse(self.output.exists())

    def test_output_under_existing_file_refuses_cleanly(self):
        # L2: --output under an existing file was a raw
        # NotADirectoryError traceback from the ZipFile open.
        blocker = self.folder / "blocker.txt"
        blocker.write_text("not a directory")
        output = blocker / "x.zip"
        self._assert_clean_refusal(
            _run_build("--output", str(output)), output)

    def test_output_with_missing_parent_refuses_cleanly(self):
        # L2: --output with a missing parent was a raw
        # FileNotFoundError traceback from the ZipFile open. The
        # parent is deliberately not created (see module docstring).
        output = self.folder / "missing_parent" / "x.zip"
        self._assert_clean_refusal(
            _run_build("--output", str(output)), output)

    def test_output_existing_directory_refuses_cleanly(self):
        # L2: --output pointing at an existing directory was a raw
        # IsADirectoryError traceback from the ZipFile open.
        self._assert_clean_refusal(
            _run_build("--output", str(self.folder)), self.folder)

    def test_healthy_build_still_writes(self):
        # Guard: the write catch must not break the healthy path.
        proc = _run_build("--output", str(self.output))
        self.assertEqual(proc.returncode, 0)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertTrue(self.output.exists())
        self.assertTrue(zipfile.is_zipfile(self.output))


if __name__ == "__main__":
    unittest.main()
