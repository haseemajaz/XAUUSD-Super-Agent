"""v2.5.175 Bundle A — research_backtest --help guidance (audit L1).

research_backtest.py:100 has a bare 90% in a help string:

    help="Use conservative 90% lower bound or point estimate in walk-forward"

argparse's _expand_help formats every help string with % against a
params dict, so the bare % is parsed as a format spec (% + space flag
+ l length + o conversion — an octal conversion demanding an
integer) and --help exits 1 with a raw TypeError traceback before
printing anything:

    TypeError: %o format: an integer is required, not dict

It is the only bare-% help string in the whole tree (verified by
grep over every help= in every .py file, both trees); every other
CLI's --help exits 0. The fix is 90%% — the scanner.py:1158
precedent ("Advisory risk per trade as %% of equity").

The test runs the CLI as a subprocess, because the surface under
test is the process exit code and stdout/stderr.
"""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run_cli(*argv):
    return subprocess.run(
        [sys.executable, str(ROOT / "research_backtest.py"), *argv],
        cwd=ROOT, capture_output=True, text=True, timeout=180)


class ResearchBacktestHelpTests(unittest.TestCase):
    def test_help_exits_zero_and_prints_usage(self):
        # L1: --help died with a raw TypeError traceback instead of
        # printing usage.
        proc = _run_cli("--help")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("Traceback", proc.stdout)
        self.assertIn("usage:", proc.stdout)
        self.assertIn("90%", proc.stdout)

    def test_help_short_flag_exits_zero(self):
        # -h takes the same path through _expand_help.
        proc = _run_cli("-h")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("usage:", proc.stdout)


if __name__ == "__main__":
    unittest.main()
