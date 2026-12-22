"""v2.5.167 Bundle A — research-CLI corrupt-input guidance (audit L1+L2).

tick_replay_cli.main() had no error handling around load_ticks /
pd.Timestamp / the replay call, so every corrupt-input shape
printed a raw traceback — same class as v2.5.164 L2, v2.5.165 L1
and v2.5.166 L3. fib_fvg_research_cli.main() called pd.read_csv
with no error handling, so garbage bytes and a missing file
tracebacked the same way (missing columns were already clean).

The tests run each CLI as a subprocess, because the surface under
test is the process exit code and stderr: a corrupt input ->
exit 1, no Traceback on stderr, one clean line naming the input
file, and no output file written; a healthy input still runs
honestly and writes its output.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="xauusd-v25167-a-"))

GOOD_TICKS = (
    "time,bid,ask\n"
    "2026-01-01T00:00:00Z,3650.0,3650.5\n"
    "2026-01-01T00:01:00Z,3650.2,3650.7\n"
    "2026-01-01T00:02:00Z,3650.1,3650.6\n"
)

GOOD_OHLCV_ROWS = ["time,open,high,low,close,volume"]
for _i in range(60):
    GOOD_OHLCV_ROWS.append(
        f"2026-01-01T{_i // 60:02d}:{_i % 60:02d}:00Z,"
        f"{3650 + _i * 0.1:.1f},{3651 + _i * 0.1:.1f},"
        f"{3649 + _i * 0.1:.1f},{3650.5 + _i * 0.1:.1f},10")
GOOD_OHLCV = "\n".join(GOOD_OHLCV_ROWS) + "\n"


def _run_cli(script, *argv):
    return subprocess.run(
        [sys.executable, str(ROOT / script), *argv],
        cwd=ROOT, capture_output=True, text=True, timeout=120)


def _tick_args(csv_path, output, entry="2026-01-01T00:00:00Z"):
    return [str(csv_path), "--side", "BUY", "--entry-not-before", entry,
            "--stop", "3640", "--target", "3660",
            "--output", str(output)]


class TickReplayCorruptInputTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(dir=TMP))
        self.output = self.folder / "tr_out.json"

    def _assert_clean_refusal(self, proc, csv_path):
        self.assertEqual(proc.returncode, 1)
        self.assertIn("tick_replay:", proc.stderr)
        self.assertIn(str(csv_path), proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertFalse(self.output.exists())

    def test_garbage_bytes_refuses_cleanly(self):
        # L1: garbage bytes were a raw UnicodeDecodeError traceback
        # from the utf-8-sig decode in load_ticks.
        csv_path = self.folder / "garbage.csv"
        csv_path.write_bytes(b"\x00\x01\x02not csv at all\xff\xfe")
        self._assert_clean_refusal(
            _run_cli("tick_replay_cli.py", *_tick_args(csv_path, self.output)),
            csv_path)

    def test_wrong_headers_refuse_cleanly(self):
        # L1: wrong headers were a raw ValueError traceback.
        csv_path = self.folder / "badheaders.csv"
        csv_path.write_text("foo,bar,baz\n1,2,3\n")
        self._assert_clean_refusal(
            _run_cli("tick_replay_cli.py", *_tick_args(csv_path, self.output)),
            csv_path)

    def test_wrong_column_count_refuses_cleanly(self):
        # L1: a short row was a raw ValueError traceback.
        csv_path = self.folder / "wrongcols.csv"
        csv_path.write_text("time,bid\n2026-01-01,100\n")
        self._assert_clean_refusal(
            _run_cli("tick_replay_cli.py", *_tick_args(csv_path, self.output)),
            csv_path)

    def test_non_numeric_bid_refuses_cleanly(self):
        # L1: a non-numeric bid was a raw ValueError traceback via
        # finite_number.
        csv_path = self.folder / "nonnum.csv"
        csv_path.write_text("time,bid,ask\n2026-01-01T00:00:00Z,abc,100\n")
        self._assert_clean_refusal(
            _run_cli("tick_replay_cli.py", *_tick_args(csv_path, self.output)),
            csv_path)

    def test_missing_file_refuses_cleanly(self):
        # L1: a missing CSV was a raw FileNotFoundError traceback.
        csv_path = self.folder / "missing.csv"
        self._assert_clean_refusal(
            _run_cli("tick_replay_cli.py", *_tick_args(csv_path, self.output)),
            csv_path)

    def test_bad_entry_not_before_refuses_cleanly(self):
        # L1: a bad --entry-not-before on a good file was a raw
        # ValueError traceback from pd.Timestamp.
        csv_path = self.folder / "good.csv"
        csv_path.write_text(GOOD_TICKS)
        self._assert_clean_refusal(
            _run_cli("tick_replay_cli.py",
                     *_tick_args(csv_path, self.output, entry="not-a-date")),
            csv_path)

    def test_healthy_file_still_replays(self):
        # Guard: the corrupt-input catch must not break the healthy
        # path — the good file still replays honestly and writes.
        csv_path = self.folder / "good.csv"
        csv_path.write_text(GOOD_TICKS)
        proc = _run_cli("tick_replay_cli.py",
                        *_tick_args(csv_path, self.output))
        self.assertEqual(proc.returncode, 0)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertTrue(self.output.exists())
        self.assertEqual(json.loads(self.output.read_text())["outcome"]["status"],
                         "CENSORED")


class FibFvgCorruptInputTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(dir=TMP))
        self.output = self.folder / "fib_out.json"

    def _assert_clean_refusal(self, proc, csv_path):
        self.assertEqual(proc.returncode, 1)
        self.assertIn("fib_fvg:", proc.stderr)
        self.assertIn(str(csv_path), proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertFalse(self.output.exists())

    def test_garbage_bytes_refuse_cleanly(self):
        # L2: garbage bytes were a raw UnicodeDecodeError traceback
        # from pd.read_csv.
        csv_path = self.folder / "garbage.csv"
        csv_path.write_bytes(b"\x00\x01\x02not csv at all\xff\xfe")
        self._assert_clean_refusal(
            _run_cli("fib_fvg_research_cli.py", str(csv_path),
                     "--output", str(self.output)),
            csv_path)

    def test_missing_file_refuses_cleanly(self):
        # L2: a missing CSV was a raw FileNotFoundError traceback
        # from pd.read_csv.
        csv_path = self.folder / "missing.csv"
        self._assert_clean_refusal(
            _run_cli("fib_fvg_research_cli.py", str(csv_path),
                     "--output", str(self.output)),
            csv_path)

    def test_missing_columns_still_refuse_cleanly(self):
        # Guard: the pre-existing missing-columns refusal (exit 1,
        # no traceback) must be unchanged by the read_csv catch.
        csv_path = self.folder / "ohlc_mc.csv"
        csv_path.write_text("time,open,high,low\n2026-01-01,1,2,3\n")
        proc = _run_cli("fib_fvg_research_cli.py", str(csv_path),
                        "--output", str(self.output))
        self.assertEqual(proc.returncode, 1)
        self.assertIn("Missing CSV columns", proc.stderr + proc.stdout)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertFalse(self.output.exists())

    def test_healthy_file_still_runs(self):
        # Guard: the read_csv catch must not break the healthy path.
        csv_path = self.folder / "ohlc_good.csv"
        csv_path.write_text(GOOD_OHLCV)
        proc = _run_cli("fib_fvg_research_cli.py", str(csv_path),
                        "--output", str(self.output))
        self.assertEqual(proc.returncode, 0)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertTrue(self.output.exists())
        self.assertIn("INSUFFICIENT_DATA", proc.stdout)


if __name__ == "__main__":
    unittest.main()
