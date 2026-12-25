"""v2.5.173 Bundle A — digest period overflow guidance (audit L1).

digest_cli.py main() guards the period parse with `except
ValueError`, but parse_period builds a timedelta from the amount
and timedelta raises OverflowError, not ValueError, past its
range — and the range is narrower than it looks: even the maximum
timedelta overflows later, when collect() resolves the window
against the current date (999999999d is a legal timedelta, but
now minus it is past datetime.min). All four shapes below exit 1
with a raw OverflowError traceback, nothing written. Sibling
shapes are clean: --period 0d exits 2 ("digest: period must be
positive"), --period 100000d exits 0. The fix converts the
OverflowError into the ValueError refusal the caller already
handles — the gold_intelligence._age_window precedent ("max_age_
hours exceeds supported duration") — naming the period, exit 2.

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
TMP = Path(tempfile.mkdtemp(prefix="xauusd-v25173-a-"))


def _run_cli(*argv):
    return subprocess.run(
        [sys.executable, str(ROOT / "digest_cli.py"), *argv],
        cwd=ROOT, capture_output=True, text=True, timeout=180)


class DigestPeriodOverflowTests(unittest.TestCase):
    def test_huge_day_amount_refuses_cleanly(self):
        # L1: 999999999999999999999d — timedelta(days=amount)
        # raises OverflowError ("Python int too large to convert
        # to C int") outside main()'s ValueError catch.
        proc = _run_cli("--period", "999999999999999999999d",
                        "--stdout-json")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("Traceback", proc.stdout)
        self.assertIn("999999999999999999999d", proc.stderr)

    def test_billion_day_amount_refuses_cleanly(self):
        # L1: 1000000000d — "days=1000000000; must have magnitude
        # <= 999999999", again a raw OverflowError traceback.
        proc = _run_cli("--period", "1000000000d", "--stdout-json")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("1000000000d", proc.stderr)

    def test_max_timedelta_overflows_at_window_resolution(self):
        # L1, the telling shape: 999999999d IS a legal timedelta,
        # so a fix that only bounds the amount at timedelta.max.days
        # would still traceback — now minus it overflows in
        # collect() ("date value out of range").
        proc = _run_cli("--period", "999999999d", "--stdout-json")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("999999999d", proc.stderr)

    def test_huge_hour_amount_refuses_cleanly(self):
        # L1: 999999999999999999999h — same OverflowError shape
        # through timedelta(hours=amount).
        proc = _run_cli("--period", "999999999999999999999h",
                        "--stdout-json")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("999999999999999999999h", proc.stderr)

    def test_zero_period_still_exits_2(self):
        # Guard: the sibling shape main() already refuses —
        # --period 0d must keep its exit 2 usage error.
        proc = _run_cli("--period", "0d", "--stdout-json")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("period must be positive", proc.stderr)

    def test_large_legal_period_still_works(self):
        # Guard: --period 100000d exits 0 with a full JSON
        # summary — the fix must not cap periods that resolve.
        proc = _run_cli("--period", "100000d", "--stdout-json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        summary = json.loads(proc.stdout)
        self.assertEqual(summary["period_label"], "100000d")
