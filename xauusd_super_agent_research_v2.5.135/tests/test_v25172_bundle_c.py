"""v2.5.172 Bundle C — research_backtest numeric/control validation (audit L2).

research_backtest.py main() guards the input load
(load_research_inputs, exit 2 via parser.error) and the output
write (v2.5.169 L1), but BacktestConfig construction and the
walk-forward / single-run execution sit outside any catch — and
BacktestConfig itself is a plain dataclass with no validation;
the checks live in _validated_config (event_backtester.py) and
real_number (research_geometry.py). The messages are good; only
the delivery is wrong: --spread nan / -1, --slippage inf,
--commission -1, --walk-forward --train-bars -1 and
--walk-forward --selection-validation-fraction 2 all exit 1 with
a raw ValueError traceback, nothing written. The same class was
fixed for backtest.py in v2.5.169 B (`backtest: <message>`,
exit 1) — this fix matches that precedent:
`research_backtest: <message>`, exit 1.

In single-run mode the walk controls (--train-bars, --test-bars,
--selection-validation-fraction, --min-selection-trades) are inert
— recorded in provenance only — so only the walk-forward shapes
traceback; the tests pin the walk-forward shapes and the healthy
run in both modes. The synthetic-OHLC fixture (700
cadence-correct M15 bars) follows the v2.5.172 audit probe3.py
pattern.

The tests run the CLI as a subprocess, because the surface under
test is the process exit code and stdout/stderr.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="xauusd-v25172-c-"))


def _make_ohlc_csv(path):
    rows = ["time,open,high,low,close,volume"]
    t = datetime(2026, 1, 2, 0, 0, tzinfo=timezone.utc)
    price = 3650.0
    for i in range(700):
        o = price
        c = price + (0.4 if i % 3 else -0.3)
        h = max(o, c) + 0.2
        l = min(o, c) - 0.2
        rows.append(f"{t.strftime('%Y-%m-%dT%H:%M:%SZ')},{o:.2f},"
                    f"{h:.2f},{l:.2f},{c:.2f},100")
        price = c
        t += timedelta(minutes=15)
    path.write_text("\n".join(rows) + "\n")


def _run_cli(*argv):
    return subprocess.run(
        [sys.executable, str(ROOT / "research_backtest.py"), *argv],
        cwd=ROOT, capture_output=True, text=True, timeout=300)


class ResearchBacktestValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp(dir=TMP))
        cls.csv = cls.folder / "ohlc.csv"
        _make_ohlc_csv(cls.csv)

    def _base(self, out_name, *extra):
        return [str(self.csv),
                "--timeframe", "M15", "--train-bars", "400",
                "--test-bars", "100",
                "--output", str(self.folder / out_name), *extra]

    def _assert_clean_refusal(self, proc, fragment, out_name):
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("Traceback", proc.stdout)
        self.assertIn("research_backtest:", proc.stderr)
        self.assertIn(fragment, proc.stderr)
        # Nothing written: no report file at this test's output path.
        self.assertFalse((self.folder / out_name).exists())

    def test_spread_nan_refuses(self):
        # L2: --spread nan raised ValueError "spread must be a
        # finite number" from _validated_config, raw traceback.
        self._assert_clean_refusal(
            _run_cli(*self._base("spread-nan.json", "--spread", "nan")),
            "spread must be a finite number", "spread-nan.json")

    def test_spread_negative_refuses(self):
        # L2: --spread -1 raised ValueError "spread outside valid
        # range", raw traceback.
        self._assert_clean_refusal(
            _run_cli(*self._base("spread-neg.json", "--spread", "-1")),
            "spread outside valid range", "spread-neg.json")

    def test_slippage_inf_refuses(self):
        # L2: --slippage inf raised ValueError "slippage must be
        # a finite number", raw traceback.
        self._assert_clean_refusal(
            _run_cli(*self._base("slippage-inf.json", "--slippage", "inf")),
            "slippage must be a finite number", "slippage-inf.json")

    def test_commission_negative_refuses(self):
        # L2: --commission -1 raised ValueError
        # "commission_per_lot_per_side outside valid range", raw
        # traceback.
        self._assert_clean_refusal(
            _run_cli(*self._base("commission-neg.json", "--commission", "-1")),
            "commission_per_lot_per_side outside valid range", "commission-neg.json")

    def test_walk_forward_train_bars_negative_refuses(self):
        # L2: --walk-forward --train-bars -1 raised ValueError
        # "train_bars must be an integer >= 1", raw traceback.
        # In single-run mode --train-bars is inert (provenance
        # only), so only the walk-forward shape matters.
        self._assert_clean_refusal(
            _run_cli(*self._base("train-neg.json", "--walk-forward",
                                 "--train-bars", "-1")),
            "train_bars must be an integer >= 1", "train-neg.json")

    def test_walk_forward_selection_fraction_refuses(self):
        # L2: --walk-forward --selection-validation-fraction 2
        # raised ValueError "selection_validation_fraction must
        # be between 0 and 1", raw traceback.
        self._assert_clean_refusal(
            _run_cli(*self._base(
                "selfrac-2.json", "--walk-forward",
                "--selection-validation-fraction", "2")),
            "selection_validation_fraction must be between 0 and 1", "selfrac-2.json")

    def test_healthy_run_still_exits_zero(self):
        # Guard: the refusal catch must not break the healthy path.
        proc = _run_cli(*self._base("rb.json"))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertTrue((self.folder / "rb.json").exists())
