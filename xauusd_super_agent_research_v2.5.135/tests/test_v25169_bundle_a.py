"""v2.5.169 Bundle A — research/demo --output write guidance (audit L1+L2).

research_backtest.py main() guards the input load (ValueError/OSError/
UnicodeError/csv.Error -> parser.error, exit 2) but the output write
sat OUTSIDE any catch, so --output to an unwritable path printed a raw
traceback: FileExistsError from atomic_write_json's mkdir when a path
component is an existing file, IsADirectoryError when --output is an
existing directory. demo_report.py main() catches ValueError from
build_report (parser.error, exit 2) but atomic_write_json(args.output,
report) sat outside the try with the same two shapes. Exit 1 and
nothing written either way — the defect is the traceback, not a write,
same class as v2.5.166 L3 (digest_cli --output) and v2.5.168 L1
(tick_replay_cli --output). The fix catches OSError around the write
and prints a clean one-line refusal naming the output path, exit 1.

The tests run the CLIs as subprocesses, because the surface under
test is the process exit code and stderr: an unwritable output ->
exit 1, no Traceback on stderr, one clean line naming the output
path, and no output file written; a healthy output still writes.
demo_report's healthy guard uses missing inputs on purpose — they
exit 0 with an honest zero-signal NOT_READY report (audit I11) —
so the guard proves the write catch, not the inputs.
"""
import datetime
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="xauusd-v25169-a-"))


def _m15_csv(path, rows=200):
    lines = ["time,open,high,low,close,volume"]
    start = datetime.datetime(2026, 1, 5, tzinfo=datetime.timezone.utc)
    for i in range(rows):
        ts = (start + datetime.timedelta(minutes=15 * i)).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
        lines.append(f"{ts},3650.0,3651.0,3649.0,3650.5,10")
    path.write_text("\n".join(lines) + "\n")


def _run_cli(script, *argv):
    return subprocess.run(
        [sys.executable, str(ROOT / script), *argv],
        cwd=ROOT, capture_output=True, text=True, timeout=180)


class ResearchBacktestOutputWriteTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(dir=TMP))
        self.csv_path = self.folder / "m15.csv"
        _m15_csv(self.csv_path)
        self.output = self.folder / "research.json"

    def _assert_clean_refusal(self, proc, output, name):
        self.assertEqual(proc.returncode, 1)
        self.assertIn(f"{name}: cannot write", proc.stderr)
        self.assertIn(str(output), proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertFalse(self.output.exists())

    def test_output_under_existing_file_refuses_cleanly(self):
        # L1: --output under an existing file was a raw
        # FileExistsError traceback from atomic_write_json's mkdir.
        blocker = self.folder / "blocker.txt"
        blocker.write_text("not a directory")
        output = blocker / "out.json"
        self._assert_clean_refusal(
            _run_cli("research_backtest.py", str(self.csv_path),
                     "--output", str(output)),
            output, "research_backtest")

    def test_output_existing_directory_refuses_cleanly(self):
        # L1: --output pointing at an existing directory was a raw
        # IsADirectoryError traceback from the atomic write.
        self._assert_clean_refusal(
            _run_cli("research_backtest.py", str(self.csv_path),
                     "--output", str(self.folder)),
            self.folder, "research_backtest")

    def test_healthy_output_still_writes(self):
        # Guard: the write catch must not break the healthy path.
        proc = _run_cli("research_backtest.py", str(self.csv_path),
                        "--output", str(self.output))
        self.assertEqual(proc.returncode, 0)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertTrue(self.output.exists())
        self.assertEqual(
            json.loads(self.output.read_text())["summary"]["trades"], 0)


class DemoReportOutputWriteTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(dir=TMP))
        self.output = self.folder / "demo.json"

    def _demo_args(self, output):
        return ["--audit", str(self.folder / "no-audit.jsonl"),
                "--outcomes", str(self.folder / "no-out.csv"),
                "--output", str(output)]

    def _assert_clean_refusal(self, proc, output):
        self.assertEqual(proc.returncode, 1)
        self.assertIn("demo_report: cannot write", proc.stderr)
        self.assertIn(str(output), proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertFalse(self.output.exists())

    def test_output_under_existing_file_refuses_cleanly(self):
        # L2: --output under an existing file was a raw
        # FileExistsError traceback from atomic_write_json's mkdir.
        blocker = self.folder / "blocker.txt"
        blocker.write_text("not a directory")
        output = blocker / "demo.json"
        self._assert_clean_refusal(
            _run_cli("demo_report.py", *self._demo_args(output)), output)

    def test_output_existing_directory_refuses_cleanly(self):
        # L2: --output pointing at an existing directory was a raw
        # IsADirectoryError traceback from the atomic write.
        self._assert_clean_refusal(
            _run_cli("demo_report.py", *self._demo_args(self.folder)),
            self.folder)

    def test_healthy_output_still_writes(self):
        # Guard: missing inputs exit 0 with an honest zero-signal
        # NOT_READY report (audit I11); the guard proves the write
        # catch, not the inputs.
        proc = _run_cli("demo_report.py", *self._demo_args(self.output))
        self.assertEqual(proc.returncode, 0)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertTrue(self.output.exists())
        self.assertEqual(
            json.loads(self.output.read_text())["acceptance_status"],
            "NOT_READY")


if __name__ == "__main__":
    unittest.main()
