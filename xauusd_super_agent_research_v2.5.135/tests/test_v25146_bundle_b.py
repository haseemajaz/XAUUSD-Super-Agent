"""v2.5.146 Bundle B — FE4 Phase 0: the multi-instance scanner recipe.

Phase 0 is documentation plus proof, no code change: the web app
stays single-symbol by construction (schema v8 is out of scope),
and watching a second symbol means one standalone scanner
instance per symbol, each in its own project folder with its own
ledger / audit log / risk state / news calendar and its own
--webhook-url.

These tests pin the recipe to reality:
- every flag the DOCS recipe names exists in `scanner.py --help`
  (run for real) — including --terminal / --login, which did not
  exist when this recipe shipped in v2.5.146 (their absence was
  pinned here then) and were added by v2.5.147 Bundle B, which
  replaced that absence pin with the presence pin below;
- the recipe's load-bearing facts are true in the code (the
  runtime lease + data dir are anchored to the project folder,
  which is why one folder per instance is required);
- the DOCS honesty statements are present (per-instance webhook
  URL, no cross-instance dedupe, shared env var warning, the
  dashboard reads one database only);
- two TradeLedger instances bound to different (account, symbol)
  profiles do not cross-contaminate: journal writes, recovery,
  commits and profile binding all stay per-instance.
"""
import hashlib
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

from trade_ledger import TradeLedger

ROOT = Path(__file__).resolve().parents[1]

RECIPE_FLAGS = ("--symbol", "--ledger", "--audit-log", "--risk-state",
                "--news-calendar", "--max-spread", "--webhook-url",
                "--terminal", "--login")


def _identity(seed):
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()


def _backdate(db_file, cycle_id, seconds):
    stamp = datetime.fromtimestamp(
        time.time() - seconds, timezone.utc).isoformat()
    conn = sqlite3.connect(str(db_file))
    conn.execute("UPDATE scan_cycles SET heartbeat_utc=? WHERE cycle_id=?",
                 (stamp, cycle_id))
    conn.commit()
    conn.close()


def _docs_section():
    docs = (ROOT / "DOCS.html").read_text(encoding="utf-8")
    start = docs.index('id="multi-instance"')
    return docs[start:docs.index("</section>", start)]


class RecipeFlagTests(unittest.TestCase):
    def test_every_recipe_flag_exists_in_scanner_help(self):
        proc = subprocess.run(
            [sys.executable, "scanner.py", "--help"],
            cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
        for flag in RECIPE_FLAGS:
            self.assertIn(flag, proc.stdout)

    def test_terminal_and_login_flags_exist(self):
        # v2.5.147 Bundle B replaced this test's original form
        # (which pinned the flags' ABSENCE, the honest state of
        # v2.5.146) with the presence pin: the feature landed, and
        # the recipe now documents the real topology.
        proc = subprocess.run(
            [sys.executable, "scanner.py", "--help"],
            cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
        self.assertIn("--terminal", proc.stdout)
        self.assertIn("--login", proc.stdout)

    def test_recipe_names_only_existing_flags(self):
        section = _docs_section()
        for flag in RECIPE_FLAGS:
            self.assertIn(flag, section)


class RecipeFactTests(unittest.TestCase):
    def test_lease_and_data_dir_are_project_anchored(self):
        # The reason the recipe requires one folder per instance:
        # DATA_DIR hangs off PROJECT_ROOT (not the cwd), and the
        # scanner takes its runtime lease inside it — two scanners
        # from one copy would fight over the same lease file.
        app_paths = (ROOT / "app_paths.py").read_text(encoding="utf-8")
        self.assertIn('DATA_DIR = PROJECT_ROOT / "data"', app_paths)
        scanner = (ROOT / "scanner.py").read_text(encoding="utf-8")
        self.assertIn('RuntimeLease(data_path(".scanner_runtime.lock"))',
                      scanner)

    def test_docs_recipe_honesty_statements(self):
        section = _docs_section()
        # Single-symbol boundary, stated up front.
        self.assertIn("single-symbol by construction", section)
        self.assertIn("one standalone scanner instance per symbol",
                      section)
        # Per-instance webhook URL + no cross-instance dedupe +
        # the shared env var warning (v2.5.144 audit condition).
        self.assertIn("--webhook-url", section)
        self.assertIn("XAUUSD_ALERT_WEBHOOK_URL", section)
        self.assertIn("no cross-instance dedupe", section)
        self.assertIn("each alert independently", section)
        # The terminal topology (v2.5.147 Bundle B): one terminal
        # copy per account, --terminal to choose, --login as an
        # assertion that is verified after connect — never a
        # password, never a login switch.
        self.assertIn("One terminal copy per account", section)
        self.assertIn("--terminal", section)
        self.assertIn("--login", section)
        self.assertIn("an assertion, not a switch", section)
        self.assertIn("no password is accepted, stored or logged",
                      section)
        self.assertIn("refuses to start if they differ", section)
        # Dashboard honesty: scanner instances never appear in the
        # web dashboard / Scan journal panel.
        self.assertIn("Scan journal panel", section)
        self.assertIn("never appear in the web dashboard", section)
        # Per-symbol caveats: gold-shaped spread default, gold news
        # calendar, unvalidated second-symbol detectors.
        self.assertIn("--max-spread", section)
        self.assertIn("gold-shaped", section)
        self.assertIn("has not been separately validated", section)

    def test_docs_nav_links_the_section(self):
        docs = (ROOT / "DOCS.html").read_text(encoding="utf-8")
        self.assertIn('<a href="#multi-instance">', docs)


class TwoInstanceIsolationTests(unittest.TestCase):
    def test_instances_do_not_cross_contaminate(self):
        with tempfile.TemporaryDirectory() as folder:
            dir_a = Path(folder) / "scanner-xauusd"
            dir_b = Path(folder) / "scanner-xagusd"
            dir_a.mkdir()
            dir_b.mkdir()
            file_a = dir_a / "xauusd.db"
            file_b = dir_b / "xagusd.db"
            self.assertNotEqual(file_a, file_b)
            a = TradeLedger(str(file_a))
            b = TradeLedger(str(file_b))
            try:
                # Each instance binds its own (account, symbol).
                self.assertTrue(a.bind_runtime_profile(
                    _identity("account-a"), "XAUUSD"))
                self.assertTrue(b.bind_runtime_profile(
                    _identity("account-b"), "XAGUSD"))
                self.assertEqual(
                    a.get_runtime_profile()["symbol"], "XAUUSD")
                self.assertEqual(
                    b.get_runtime_profile()["symbol"], "XAGUSD")
                # A binding from the other instance is refused.
                with self.assertRaises(ValueError):
                    b.bind_runtime_profile(
                        _identity("account-a"), "XAUUSD")

                # Journal activity in A is invisible to B.
                a.begin_cycle("a-cycle", 1, owner="other-process")
                _backdate(file_a, "a-cycle", 400)  # lease lapsed
                self.assertEqual(a.recover_cycles(), 1)
                self.assertEqual(b.recover_cycles(), 0)
                self.assertIsNone(b.cycle_state("a-cycle"))
                self.assertEqual(b.commit_cycle("a-cycle"), "unknown")

                # A's own lifecycle completes in A only.
                self.assertEqual(a.commit_cycle("a-cycle"),
                                 "committed_after_recovery")
                self.assertEqual(a.cycle_state("a-cycle"),
                                 "committed_after_recovery")
                self.assertIsNone(b.cycle_state("a-cycle"))

                # And in the other direction: B's cycles stay B's.
                b.begin_cycle("b-cycle", 1)
                self.assertEqual(b.commit_cycle("b-cycle"), "committed")
                self.assertIsNone(a.cycle_state("b-cycle"))
            finally:
                a.close()
                b.close()


if __name__ == "__main__":
    unittest.main()
