"""v2.5.171 Bundle A — scanner CLI argument validation (audit L1).

parse_args() took --interval/--minconf/--mingrade/--cooldown/--bars/
--risk-pct/--max-spread/--max-daily-loss-pct/--symbol/--tfs with no
range or shape check, and __main__ caught only sqlite3.DatabaseError
around XAUUSDScanner(...).start(). The downstream validators raise
good ValueErrors (SignalFilter min_confidence [0,100] and min_grade
A/B/C/D/X; RiskManager risk_pct / max_daily_loss_pct / max_spread;
MT5Feed nonempty symbol and bars > 0; AlertDeduplicator cooldown >
0), so on a Windows machine with MT5 present an out-of-range flag
surfaced as a raw ValueError traceback — the one exception class
__main__ does not catch. On this Linux box the MT5-missing gate
exits first, which is why no earlier study caught it; --interval 0
and --tfs "" have no validator anywhere at all (silently accepted).

The fix validates at the boundary, in parse_args() itself, with
argparse type= validators (exit 2, usage error) — the same shape
parse_args already uses for --webhook-url/--webhook-events — so the
refusal is identical on Windows and on this box, firing before the
MT5 gate. Every shape below is therefore observable as a subprocess
here: exit 2, argparse usage error naming the argument, no
Traceback; healthy args still reach the MT5 gate (exit 1, clean).
The Windows end-to-end traceback itself is code-verified, not
live-run — the tests pin the boundary refusal, which is what makes
the Windows path clean too. risk_pct is (0, 100]: RiskManager
rejects 0, so the boundary does too.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="xauusd-v25171-a-"))
# v2.5.172 (Bundle A, test-only): this was a hard-coded
# Path("/home/hatch/.xau-venv/bin/python"), which does not exist
# on the GitHub runner — CI #45 tag and #46 main both failed
# with 12 FileNotFoundError errors in ScannerCliValidationTests
# while the local gate stayed green only because the venv exists
# on this box. sys.executable is the interpreter running the
# suite, on every machine.
VENV = Path(sys.executable)


def _run_scanner(*argv):
    return subprocess.run(
        [str(VENV), str(ROOT / "scanner.py"), *argv],
        cwd=ROOT, capture_output=True, text=True, timeout=180)


class ScannerCliValidationTests(unittest.TestCase):
    def _assert_usage_refusal(self, proc, flag):
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn(flag, proc.stderr)
        # argparse prints "scanner.py: error: argument --flag: ..."
        # for a type= refusal (ArgumentTypeError carries no "invalid"
        # word of its own — only choices/type-conversion errors do).
        self.assertIn("error: argument", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("Traceback", proc.stdout)

    def test_minconf_above_100_refuses(self):
        # L1: --minconf 200 reached SignalFilter on Windows and
        # tracebacked ValueError: minimum confidence must be in [0,100].
        self._assert_usage_refusal(_run_scanner("--minconf", "200"), "--minconf")

    def test_minconf_below_0_refuses(self):
        self._assert_usage_refusal(_run_scanner("--minconf", "-1"), "--minconf")

    def test_mingrade_unknown_refuses(self):
        # L1: --mingrade Z reached SignalFilter and tracebacked
        # ValueError: min_grade must be A/B/C/D/X.
        self._assert_usage_refusal(_run_scanner("--mingrade", "Z"), "--mingrade")

    def test_cooldown_nonpositive_refuses(self):
        # L1: --cooldown -1 reached AlertDeduplicator and tracebacked.
        self._assert_usage_refusal(_run_scanner("--cooldown", "-1"), "--cooldown")
        self._assert_usage_refusal(_run_scanner("--cooldown", "0"), "--cooldown")

    def test_bars_nonpositive_refuses(self):
        # L1: --bars 0 reached mt5_feed (bars <= 0) and tracebacked.
        self._assert_usage_refusal(_run_scanner("--bars", "0"), "--bars")
        self._assert_usage_refusal(_run_scanner("--bars", "-5"), "--bars")

    def test_risk_pct_out_of_range_refuses(self):
        # L1: --risk-pct -1 / 200 reached RiskManager and tracebacked
        # ValueError: risk_pct must be between 0 and 100. 0 is
        # rejected too: RiskManager requires 0 < risk_pct.
        self._assert_usage_refusal(_run_scanner("--risk-pct", "-1"), "--risk-pct")
        self._assert_usage_refusal(_run_scanner("--risk-pct", "0"), "--risk-pct")
        self._assert_usage_refusal(_run_scanner("--risk-pct", "200"), "--risk-pct")

    def test_max_spread_negative_refuses(self):
        # L1: --max-spread -1 reached RiskManager and tracebacked
        # ValueError: max_spread_price cannot be negative.
        self._assert_usage_refusal(_run_scanner("--max-spread", "-1"), "--max-spread")

    def test_max_daily_loss_pct_out_of_range_refuses(self):
        # L1: --max-daily-loss-pct 0 reached RiskManager and
        # tracebacked ValueError: max_daily_loss_pct must be between
        # 0 and 100. 0 is rejected too: RiskManager requires 0 < it.
        self._assert_usage_refusal(
            _run_scanner("--max-daily-loss-pct", "0"), "--max-daily-loss-pct")
        self._assert_usage_refusal(
            _run_scanner("--max-daily-loss-pct", "200"), "--max-daily-loss-pct")

    def test_symbol_empty_refuses(self):
        # L1: --symbol "" reached MT5Feed and tracebacked ValueError:
        # Symbol must be a nonempty string.
        self._assert_usage_refusal(_run_scanner("--symbol", ""), "--symbol")

    def test_tfs_empty_refuses(self):
        # L1: --tfs "" has no validator anywhere and split to [""];
        # it is now refused at the boundary.
        self._assert_usage_refusal(_run_scanner("--tfs", ""), "--tfs")
        self._assert_usage_refusal(_run_scanner("--tfs", "M1,,M5"), "--tfs")

    def test_interval_nonpositive_refuses(self):
        # L1: --interval 0 / -5 has no validator anywhere (only the
        # 0.5 s sleep floor bounded it); it is now refused.
        self._assert_usage_refusal(_run_scanner("--interval", "0"), "--interval")
        self._assert_usage_refusal(_run_scanner("--interval", "-5"), "--interval")

    def test_healthy_args_still_reach_mt5_gate(self):
        # Guard: the boundary validation must not break the healthy
        # path — valid args reach the MT5-missing gate, exit 1, clean.
        proc = _run_scanner("--minconf", "72", "--mingrade", "B",
                            "--cooldown", "15", "--bars", "500",
                            "--risk-pct", "0.5", "--max-spread", "0.6",
                            "--max-daily-loss-pct", "2", "--symbol", "XAUUSD",
                            "--tfs", "M1,M5", "--interval", "10")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("MetaTrader5 module NOT FOUND", proc.stdout)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("Traceback", proc.stdout)


if __name__ == "__main__":
    unittest.main()
