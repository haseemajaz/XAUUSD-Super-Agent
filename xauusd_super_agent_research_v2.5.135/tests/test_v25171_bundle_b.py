"""v2.5.171 Bundle B — ledger wrong-schema guidance (audit L2).

TradeLedger._check_initial_schema deliberately raises RuntimeError
for a newer schema ("Ledger schema 7 is newer than supported 3")
and for a research database ("Web research database is not a paper
ledger; select the correct isolated database"), but ledger_cli.main()
caught only sqlite3.DatabaseError. All four commands tracebacked
identically, exit 1, on a valid SQLite DB with the wrong schema —
an easy operator mistake, since scanner.db and super_agent.db both
live in data/. The messages are good; only the delivery is wrong.

The fix catches RuntimeError in ledger_cli.main() alongside
sqlite3.DatabaseError and prints the shared recovery guidance,
exit 1 — the v2.5.164 comment block already describes this shape
("a DB that opens but cannot be queried fails the same way"). The
file is left untouched in both shapes.

The tests run ledger_cli as a subprocess, because the surface under
test is the process exit code and stdout/stderr: research DB ->
exit 1, no Traceback, the RuntimeError message carried in the
guidance, file byte-identical; garbage DB and healthy ledger guards
unchanged.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import database as db
from trade_ledger import TradeLedger

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="xauusd-v25171-b-"))


def _run_cli(*argv):
    return subprocess.run(
        [sys.executable, str(ROOT / "ledger_cli.py"), *argv],
        cwd=ROOT, capture_output=True, text=True, timeout=120)


class LedgerCliWrongSchemaTests(unittest.TestCase):
    def _research_db(self, folder):
        # A valid research scanner.db (schema v7) in scratch: patch
        # the module-level paths, never the real data dir.
        patchers = [patch.object(db, "DB_PATH", Path(folder) / "scanner.db"),
                    patch.object(db, "DATA_DIR", Path(folder))]
        for p in patchers:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in patchers])
        db.init_db()
        return Path(folder) / "scanner.db"

    def _research_tables_db(self, folder):
        # A valid SQLite DB carrying research tables but a ledger-era
        # user_version, so the research-table guard fires instead of
        # the newer-schema guard.
        import sqlite3
        path = Path(folder) / "research_tables.db"
        conn = sqlite3.connect(str(path))
        conn.execute("CREATE TABLE setups (id INTEGER PRIMARY KEY)")
        conn.execute("CREATE TABLE all_signals (id INTEGER PRIMARY KEY)")
        conn.execute("PRAGMA user_version = 1")
        conn.commit()
        conn.close()
        return path

    def _assert_guided_refusal(self, proc, message):
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("Database could not be opened", proc.stdout)
        self.assertIn(message, proc.stdout)
        self.assertIn("left untouched", proc.stdout)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("Traceback", proc.stdout)

    def test_summary_on_research_db_prints_guidance_not_traceback(self):
        # L2: --db at a research scanner.db (schema 7) was a raw
        # RuntimeError traceback from _check_initial_schema.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            research = self._research_db(folder)
            before = research.read_bytes()
            proc = _run_cli("summary", "--db", str(research))
            self._assert_guided_refusal(
                proc, "Ledger schema 7 is newer than supported 3")
            self.assertEqual(research.read_bytes(), before)

    def test_all_commands_on_research_db_refuse_cleanly(self):
        # L2: all four commands tracebacked identically.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            research = self._research_db(folder)
            for command in ("open", "recent-candles", "matches"):
                proc = _run_cli(command, "--db", str(research))
                self._assert_guided_refusal(
                    proc, "Ledger schema 7 is newer than supported 3")

    def test_research_tables_db_refuses_cleanly(self):
        # L2: the research-table guard raises the same RuntimeError.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            research = self._research_tables_db(folder)
            before = research.read_bytes()
            proc = _run_cli("summary", "--db", str(research))
            self._assert_guided_refusal(
                proc, "Web research database is not a paper ledger")
            self.assertEqual(research.read_bytes(), before)

    def test_healthy_ledger_still_works(self):
        # Guard: the wider catch must not break the healthy path.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            ledger_path = Path(folder) / "ledger.db"
            ledger = TradeLedger(str(ledger_path))
            try:
                summary = ledger.summary()
            finally:
                ledger.close()
            self.assertEqual(summary["completed"], 0)
            proc = _run_cli("summary", "--db", str(ledger_path))
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)


if __name__ == "__main__":
    unittest.main()
