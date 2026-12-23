"""v2.5.168 Bundle A — tick_replay output-write guidance (audit L1).

tick_replay_cli.main() catches ValueError + OSError around load/replay
(v2.5.167) but the output write below stayed OUTSIDE the catch on
purpose, so --output to an unwritable path printed a raw traceback:
FileExistsError from output.parent.mkdir when a path component is an
existing file, FileNotFoundError when it is under /proc. Exit 1 and
nothing written either way — the defect is the traceback, not a
write, same class as v2.5.166 L3 (digest_cli --output). The fix
catches OSError around mkdir + the atomic write and prints a clean
one-line refusal naming the output path, exit 1.

The tests run the CLI as a subprocess, because the surface under
test is the process exit code and stderr: an unwritable output ->
exit 1, no Traceback on stderr, one clean line naming the output
path, and no output file written; a healthy output still writes.
The in-process blocked-commit expectation in
test_v2536_tick_integrity.py is updated alongside (it asserted
main() RAISES PermissionError — that expectation encoded the
traceback behaviour).
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="xauusd-v25168-a-"))

GOOD_TICKS = (
    "time,bid,ask\n"
    "2026-01-01T00:00:00Z,3650.0,3650.5\n"
    "2026-01-01T00:01:00Z,3650.2,3650.7\n"
    "2026-01-01T00:02:00Z,3650.1,3650.6\n"
)


def _run_cli(*argv):
    return subprocess.run(
        [sys.executable, str(ROOT / "tick_replay_cli.py"), *argv],
        cwd=ROOT, capture_output=True, text=True, timeout=120)


def _tick_args(csv_path, output, entry="2026-01-01T00:00:00Z"):
    return [str(csv_path), "--side", "BUY", "--entry-not-before", entry,
            "--stop", "3640", "--target", "3660",
            "--output", str(output)]


class TickReplayOutputWriteTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(dir=TMP))
        self.csv_path = self.folder / "good.csv"
        self.csv_path.write_text(GOOD_TICKS)
        self.output = self.folder / "tr_out.json"

    def _assert_clean_refusal(self, proc, output):
        self.assertEqual(proc.returncode, 1)
        self.assertIn("tick_replay: cannot write", proc.stderr)
        self.assertIn(str(output), proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertFalse(self.output.exists())

    def test_output_under_existing_file_refuses_cleanly(self):
        # L1: --output under an existing file was a raw
        # FileExistsError traceback from output.parent.mkdir.
        blocker = self.folder / "blocker"
        blocker.write_text("not a directory")
        output = blocker / "out.json"
        self._assert_clean_refusal(
            _run_cli(*_tick_args(self.csv_path, output)), output)

    def test_output_to_proc_refuses_cleanly(self):
        # L1: --output under /proc was a raw FileNotFoundError
        # traceback from output.parent.mkdir.
        output = Path("/proc/nope-v25168/out.json")
        self._assert_clean_refusal(
            _run_cli(*_tick_args(self.csv_path, output)), output)

    def test_healthy_output_still_writes(self):
        # Guard: the write catch must not break the healthy path —
        # the good file still replays honestly and writes.
        proc = _run_cli(*_tick_args(self.csv_path, self.output))
        self.assertEqual(proc.returncode, 0)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertTrue(self.output.exists())
        self.assertEqual(json.loads(self.output.read_text())["outcome"]["status"],
                         "CENSORED")


if __name__ == "__main__":
    unittest.main()
