"""v2.5.173 Bundle B — doctor port range + prune retention hardening
(audit L2 + I7).

doctor_cli.py check_port() binds 127.0.0.1:<port> and catches only
OSError (the in-use shape -> WARN). An out-of-range port raises
OverflowError from bind(), which escapes run_checks and main()
entirely — exit 1 with a raw traceback, after the other 17 checks
have already printed. Sibling shapes are clean: --port abc exits
2 (argparse), --port 0 PASSes (binds an ephemeral port). The fix
validates 0-65535 at the boundary in main() (exit 2, the same
shape as --port abc and --prune-journal-days 0).

The same OverflowError class also reaches the prune failure line:
--prune-journal-days 999999999999999999999 fails closed and
honest (nothing deleted) but the line says "research journal
unavailable" — it blames the journal for what is really an
out-of-range flag value, and never names the value. The fix names
the requested retention in the failure line, so the operator sees
which flag value failed and why.

The tests run the CLI as a subprocess, because the surface under
test is the process exit code and stdout/stderr.
"""
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="xauusd-v25173-b-"))


def _run_cli(*argv):
    return subprocess.run(
        [sys.executable, str(ROOT / "doctor_cli.py"), *argv],
        cwd=ROOT, capture_output=True, text=True, timeout=180)


class DoctorPortRangeTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(dir=TMP))

    def test_negative_port_refuses_cleanly(self):
        # L2: --port -1 was a raw OverflowError traceback from
        # sock.bind() inside check_port, exit 1.
        proc = _run_cli("--data-dir", str(self.folder), "--port", "-1")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("Traceback", proc.stdout)
        self.assertIn("-1", proc.stderr)

    def test_port_just_above_range_refuses_cleanly(self):
        # L2: --port 65536, same OverflowError shape.
        proc = _run_cli("--data-dir", str(self.folder),
                        "--port", "65536")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("65536", proc.stderr)

    def test_huge_port_refuses_cleanly(self):
        # L2: --port 999999, same OverflowError shape.
        proc = _run_cli("--data-dir", str(self.folder),
                        "--port", "999999")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("999999", proc.stderr)

    def test_non_integer_port_still_exits_2(self):
        # Guard: --port abc must keep its argparse exit 2.
        proc = _run_cli("--data-dir", str(self.folder), "--port", "abc")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_port_zero_still_passes(self):
        # Guard: --port 0 binds an ephemeral port and PASSes —
        # the range check must keep 0 valid.
        proc = _run_cli("--data-dir", str(self.folder), "--port", "0")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("[PASS] port: 127.0.0.1:0 is free", proc.stdout)

    def test_port_5000_still_passes(self):
        # Guard: the default port keeps its PASS.
        proc = _run_cli("--data-dir", str(self.folder), "--port", "5000")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("[PASS] port: 127.0.0.1:5000 is free", proc.stdout)


class DoctorPruneHugeDaysTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(dir=TMP))
        conn = sqlite3.connect(str(self.folder / "scanner.db"))
        conn.execute("CREATE TABLE scan_cycles (cycle_id TEXT, "
                     "state TEXT, started_utc TEXT)")
        conn.execute("INSERT INTO scan_cycles VALUES "
                     "('c1','committed','2026-01-01T00:00:00+00:00')")
        conn.commit()
        conn.close()

    def test_huge_prune_days_names_the_flag_value(self):
        # I7: --prune-journal-days 999999999999999999999 failed
        # closed with an honest prune line and nothing deleted,
        # but the line blamed the journal ("research journal
        # unavailable") and never named the out-of-range value.
        huge = "999999999999999999999"
        proc = _run_cli("--data-dir", str(self.folder), "--port", "0",
                        "--prune-journal-days", huge)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("Traceback", proc.stdout)
        self.assertIn("nothing was deleted", proc.stdout)
        self.assertIn(huge, proc.stdout)
        # Nothing deleted: the seeded row survives the failed prune.
        conn = sqlite3.connect(str(self.folder / "scanner.db"))
        rows = conn.execute(
            "SELECT cycle_id FROM scan_cycles").fetchall()
        conn.close()
        self.assertEqual(rows, [("c1",)])

    def test_ordinary_prune_still_works(self):
        # Guard: a sane retention keeps pruning and reporting.
        proc = _run_cli("--data-dir", str(self.folder), "--port", "0",
                        "--prune-journal-days", "90")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("prune: research journal: deleted 1 cycles",
                      proc.stdout)
