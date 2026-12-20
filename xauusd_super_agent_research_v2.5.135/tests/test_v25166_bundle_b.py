"""v2.5.166 Bundle B — digest output write guidance (audit L3).

digest_cli.main() calls dest.parent.mkdir() and dest.write_text()
with no error handling, so an unwritable --output path prints a
raw traceback — same class as v2.5.164 L2 and v2.5.165 L1 (a CLI
surfaces a traceback where the project's own standard is a clean
refusal). The digest itself is unaffected: --stdout-json and the
default output path are fine.

The tests run the CLI as a subprocess, because the surface under
test is the process exit code and stderr: an unwritable path ->
exit 1, no Traceback on stderr, one clean line naming the path;
a healthy --output to a fresh subdirectory still writes the file.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="xauusd-v25166-"))


def _run_cli(*argv):
    return subprocess.run(
        [sys.executable, str(ROOT / "digest_cli.py"), *argv],
        cwd=ROOT, capture_output=True, text=True, timeout=120)


class DigestOutputWriteTests(unittest.TestCase):
    def test_output_under_proc_refuses_cleanly(self):
        # L3: --output /proc/nope/digest.html was a raw
        # FileNotFoundError traceback from mkdir.
        proc = _run_cli("--output", "/proc/nope/digest.html")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("digest:", proc.stderr)
        self.assertIn("/proc/nope/digest.html", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_output_under_a_file_refuses_cleanly(self):
        # L3: --output <existing-file>/out.html was a raw
        # FileExistsError traceback from mkdir.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            blocker = Path(folder) / "blocker"
            blocker.write_text("x")
            proc = _run_cli("--output", str(blocker / "out.html"))
            self.assertEqual(proc.returncode, 1)
            self.assertIn("digest:", proc.stderr)
            self.assertIn("out.html", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)

    def test_output_to_fresh_subdirectory_still_writes(self):
        # Guard: the OSError catch must not break the healthy path.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            dest = Path(folder) / "fresh" / "digest.html"
            proc = _run_cli("--output", str(dest))
            self.assertEqual(proc.returncode, 0)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertTrue(dest.exists())
            self.assertIn("<html", dest.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
