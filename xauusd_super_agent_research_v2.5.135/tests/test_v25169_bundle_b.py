"""v2.5.169 Bundle B — backtest.py CLI argument validation (audit L3).

backtest.py's __main__ block passed parsed args straight through to
run_backtest with no guard, so --bars 5 / --minconf 200 / --risk -1 /
--balance 0 all exited 1 with a raw ValueError traceback from inside
run_backtest (via _backtest_integer / _backtest_confidence /
_runner_settings). The validation messages themselves are good — they
just need the clean-refusal delivery: the __main__ block now catches
ValueError and prints a one-line refusal ("backtest: <exc>"), exit 1,
matching the one-line refusal style the other CLIs use
(tick_replay / fib_fvg / digest / research_backtest / demo_report
all exit 1 with a refusal on stderr). The audit left exit 1 vs
parser.error exit 2 open; exit 1 is picked because the refusal is a
runtime validation failure, not an argparse usage error, and it keeps
every CLI refusal on the same exit code.

The tests run the CLI as a subprocess, because the surface under
test is the process exit code and stderr: an out-of-range argument
-> exit 1, no Traceback on stderr, one clean line carrying the
validation message; valid args (--bars 200) still run cleanly,
exit 0, no traceback.
"""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run_cli(*argv):
    return subprocess.run(
        [sys.executable, str(ROOT / "backtest.py"), *argv],
        cwd=ROOT, capture_output=True, text=True, timeout=180)


class BacktestArgumentValidationTests(unittest.TestCase):
    def _assert_clean_refusal(self, proc, message):
        self.assertEqual(proc.returncode, 1)
        self.assertIn("backtest:", proc.stderr)
        self.assertIn(message, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_bars_below_minimum_refuses_cleanly(self):
        # L3: --bars 5 was a raw ValueError traceback from
        # _backtest_integer ("bars must be an integer >= 180").
        self._assert_clean_refusal(
            _run_cli("--bars", "5"),
            "bars must be an integer >= 180")

    def test_minconf_above_100_refuses_cleanly(self):
        # L3: --minconf 200 was a raw ValueError traceback from
        # _backtest_confidence ("minimum confidence must be between
        # 0 and 100").
        self._assert_clean_refusal(
            _run_cli("--minconf", "200", "--bars", "200"),
            "minimum confidence must be between 0 and 100")

    def test_negative_risk_refuses_cleanly(self):
        # L3: --risk -1 was a raw ValueError traceback from
        # _runner_settings ("balance must be positive and risk
        # percentage in (0,100]").
        self._assert_clean_refusal(
            _run_cli("--risk", "-1", "--bars", "200"),
            "balance must be positive and risk percentage in (0,100]")

    def test_zero_balance_refuses_cleanly(self):
        # L3: --balance 0 was the same raw ValueError traceback
        # from _runner_settings.
        self._assert_clean_refusal(
            _run_cli("--balance", "0", "--bars", "200"),
            "balance must be positive and risk percentage in (0,100]")

    def test_valid_args_still_run_cleanly(self):
        # Guard: the ValueError catch must not break the healthy
        # path — valid args run cleanly, exit 0, no traceback
        # (no MT5 data on this box, honest empty run).
        proc = _run_cli("--bars", "200")
        self.assertEqual(proc.returncode, 0)
        self.assertNotIn("Traceback", proc.stderr)


if __name__ == "__main__":
    unittest.main()
