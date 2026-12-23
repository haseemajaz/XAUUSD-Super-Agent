"""v2.5.168 Bundle B — fib_fvg remaining traceback shapes (audit L2).

fib_fvg_research_cli.main() wrapped only pd.read_csv (v2.5.167 L2).
Three further shapes escaped with a raw traceback, all exit 1:
(a) valid CSV with duplicate / non-chronological timestamps ->
ValueError from _validated_frame via backtest_fvg_timeframe;
(b) one garbage timestamp string in the time column -> ValueError
from pd.to_datetime; (c) unwritable --output -> FileExistsError
from path.parent.mkdir. The fix catches ValueError around the
to_datetime conversion and the backtest call (clean refusal naming
the input file) and OSError around mkdir + write_text (clean
refusal naming the output path), exit 1, nothing written.

The tests run the CLI as a subprocess, because the surface under
test is the process exit code and stderr: a bad shape -> exit 1,
no Traceback on stderr, one clean line naming the input/output
file, and no output file written; a healthy file still runs
honestly and writes its output.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="xauusd-v25168-b-"))


def _ohlcv_rows(times=None):
    rows = ["time,open,high,low,close,volume"]
    times = times or [f"2026-01-01T{i // 60:02d}:{i % 60:02d}:00Z"
                      for i in range(60)]
    for i, stamp in enumerate(times):
        rows.append(
            f"{stamp},{3650 + i * 0.1:.1f},{3651 + i * 0.1:.1f},"
            f"{3649 + i * 0.1:.1f},{3650.5 + i * 0.1:.1f},10")
    return "\n".join(rows) + "\n"


GOOD_OHLCV = _ohlcv_rows()


def _run_cli(csv_path, output):
    return subprocess.run(
        [sys.executable, str(ROOT / "fib_fvg_research_cli.py"),
         str(csv_path), "--output", str(output)],
        cwd=ROOT, capture_output=True, text=True, timeout=120)


class FibFvgRemainingShapesTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(dir=TMP))
        self.output = self.folder / "fib_out.json"

    def _assert_clean_refusal(self, proc, named_path):
        self.assertEqual(proc.returncode, 1)
        self.assertIn("fib_fvg:", proc.stderr)
        self.assertIn(str(named_path), proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertFalse(self.output.exists())

    def test_duplicate_timestamps_refuse_cleanly(self):
        # L2(a): duplicate timestamps were a raw ValueError
        # traceback from _validated_frame.
        times = [f"2026-01-01T{i // 60:02d}:{i % 60:02d}:00Z"
                 for i in range(60)]
        times[1] = times[0]
        csv_path = self.folder / "dup.csv"
        csv_path.write_text(_ohlcv_rows(times))
        self._assert_clean_refusal(_run_cli(csv_path, self.output), csv_path)

    def test_non_chronological_timestamps_refuse_cleanly(self):
        # L2(a): non-chronological timestamps were a raw ValueError
        # traceback from _validated_frame.
        times = [f"2026-01-01T{i // 60:02d}:{i % 60:02d}:00Z"
                 for i in range(60)]
        times[0], times[1] = times[1], times[0]
        csv_path = self.folder / "nonchrono.csv"
        csv_path.write_text(_ohlcv_rows(times))
        self._assert_clean_refusal(_run_cli(csv_path, self.output), csv_path)

    def test_garbage_timestamp_refuses_cleanly(self):
        # L2(b): one garbage timestamp string was a raw ValueError
        # traceback from pd.to_datetime.
        times = [f"2026-01-01T{i // 60:02d}:{i % 60:02d}:00Z"
                 for i in range(60)]
        times[2] = "not-a-date"
        csv_path = self.folder / "badtime.csv"
        csv_path.write_text(_ohlcv_rows(times))
        self._assert_clean_refusal(_run_cli(csv_path, self.output), csv_path)

    def test_output_under_existing_file_refuses_cleanly(self):
        # L2(c): --output under an existing file was a raw
        # FileExistsError traceback from path.parent.mkdir.
        csv_path = self.folder / "good.csv"
        csv_path.write_text(GOOD_OHLCV)
        blocker = self.folder / "blocker"
        blocker.write_text("not a directory")
        output = blocker / "out.json"
        proc = _run_cli(csv_path, output)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("fib_fvg: cannot write", proc.stderr)
        self.assertIn(str(output), proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertFalse(output.exists())

    def test_output_to_proc_refuses_cleanly(self):
        # L2(c): --output under /proc was a raw FileNotFoundError
        # traceback from path.parent.mkdir.
        csv_path = self.folder / "good.csv"
        csv_path.write_text(GOOD_OHLCV)
        output = Path("/proc/nope-v25168/out.json")
        proc = _run_cli(csv_path, output)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("fib_fvg: cannot write", proc.stderr)
        self.assertIn(str(output), proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertFalse(self.output.exists())

    def test_healthy_file_still_runs(self):
        # Guard: the new catches must not break the healthy path.
        csv_path = self.folder / "good.csv"
        csv_path.write_text(GOOD_OHLCV)
        proc = _run_cli(csv_path, self.output)
        self.assertEqual(proc.returncode, 0)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertTrue(self.output.exists())
        self.assertEqual(json.loads(self.output.read_text())["status"],
                         "INSUFFICIENT_DATA")


if __name__ == "__main__":
    unittest.main()
