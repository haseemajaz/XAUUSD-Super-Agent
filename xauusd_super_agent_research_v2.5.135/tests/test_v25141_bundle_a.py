"""v2.5.141 Bundle A — first-run honesty (audit F1 + F2 + F3).

F1: filenames named in the current START_HERE and WINDOWS_MT5_SMOKE.md
    must exist in the shipped tree — prose references get the same
    protection code references already have. (START_SERVER.bat did not
    exist; the launcher is START.bat.)
F2: `python scanner.py` without the MetaTrader5 package exits 1 with
    the one-line guidance, not a raw import traceback.
F3: a corrupt database at startup still fails closed and leaves the
    file byte-identical, but both entry points now print the recovery
    guidance (snapshot restore / pre-migration backups) first.
"""
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT.parent  # wrapper: project folder + browser_edition/
START_HERE = ROOT / "START_HERE_v2.5.144.md"
SMOKE = ROOT / "WINDOWS_MT5_SMOKE.md"

_FILE_TOKEN = re.compile(r"[\w./\-]+\.(?:bat|py|md|html|txt|json|csv|cjs|js)")
# Files the release builder generates into the package (never in the
# source tree). build_release.py is asserted to still generate them,
# so this exception cannot silently rot.
_GENERATED = {"release_info.json"}
_EXCLUDE_DIRS = {"archive", "HELPING_DOCS", "docs", "logs",
                 "__pycache__", ".ruff_cache", "node_modules",
                 "validation_previews", ".git"}


def _named_files(doc: Path) -> set:
    text = doc.read_text(encoding="utf-8")
    names = set()
    for token in re.findall(r"`([^`\n]+)`|\]\(([^)\n]+)\)", text):
        for cand in _FILE_TOKEN.findall(token[0] or token[1]):
            names.add(cand)
    return names


def _shipped_basenames() -> set:
    names = set()
    for base in (ROOT, PACKAGE / "browser_edition"):
        for path in base.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(base)
            if any(part in _EXCLUDE_DIRS for part in rel.parts):
                continue
            names.add(path.name)
    return names


class DocsReferenceTests(unittest.TestCase):
    def test_current_docs_exist(self):
        self.assertTrue(START_HERE.exists())
        self.assertTrue(SMOKE.exists())

    def test_no_doc_names_the_missing_launcher(self):
        for doc in (START_HERE, SMOKE):
            self.assertNotIn("START_SERVER", doc.read_text(encoding="utf-8"),
                             f"{doc.name} still names START_SERVER.bat")

    def test_every_named_file_exists_in_shipped_tree(self):
        basenames = _shipped_basenames()
        builder = (ROOT / "build_release.py").read_text(encoding="utf-8")
        for name in _GENERATED:
            self.assertIn(name, builder)
        for doc in (START_HERE, SMOKE):
            named = _named_files(doc)
            self.assertTrue(named, f"no file references extracted from {doc.name}")
            for name in sorted(named):
                ok = ((ROOT / name).exists()
                      or Path(name).name in basenames
                      or Path(name).name in _GENERATED)
                self.assertTrue(ok, f"{doc.name} names {name}, "
                                    "which is not in the shipped tree")

    def test_start_here_points_at_the_real_launcher(self):
        self.assertIn("START.bat", _named_files(START_HERE))
        self.assertTrue((ROOT / "START.bat").exists())


def _copy_tree(dst: Path) -> Path:
    shutil.copytree(
        ROOT, dst,
        ignore=shutil.ignore_patterns("__pycache__", ".ruff_cache"))
    return dst


class ScannerMissingMt5Tests(unittest.TestCase):
    def test_scanner_without_metatrader5_exits_cleanly(self):
        with tempfile.TemporaryDirectory() as folder:
            blocker = Path(folder) / "blocker"
            blocker.mkdir()
            (blocker / "MetaTrader5.py").write_text(
                "raise ImportError('blocked by test')\n", encoding="utf-8")
            import os
            env = dict(os.environ, PYTHONPATH=str(blocker))
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scanner.py")],
                cwd=ROOT, env=env, capture_output=True, text=True,
                timeout=120)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("NOT FOUND", proc.stdout)
        self.assertIn("pip install MetaTrader5", proc.stdout)
        self.assertNotIn("Traceback", proc.stderr)


class CorruptDbGuidanceTests(unittest.TestCase):
    def test_server_corrupt_db_prints_restore_guidance(self):
        with tempfile.TemporaryDirectory() as folder:
            tree = _copy_tree(Path(folder) / "tree")
            db = tree / "data" / "scanner.db"
            db.write_bytes(b"NOT A DATABASE - corrupt test bytes")
            before = db.read_bytes()
            proc = subprocess.run(
                [sys.executable, "server.py"], cwd=tree,
                capture_output=True, text=True, timeout=120)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("left untouched", proc.stdout)
            self.assertIn("snapshot_cli.py restore", proc.stdout)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertEqual(db.read_bytes(), before)

    def test_scanner_corrupt_ledger_prints_backup_guidance(self):
        with tempfile.TemporaryDirectory() as folder:
            tree = _copy_tree(Path(folder) / "tree")
            stub = Path(folder) / "stub"
            stub.mkdir()
            (stub / "MetaTrader5.py").write_text(
                "".join(f"TIMEFRAME_{tf} = {i}\n" for i, tf in enumerate(
                    ("M1", "M5", "M15", "M30", "H1", "H4", "D1", "W1"))),
                encoding="utf-8")
            ledger = Path(folder) / "ledger.db"
            ledger.write_bytes(b"NOT A DATABASE - corrupt test bytes")
            before = ledger.read_bytes()
            import os
            env = dict(os.environ, PYTHONPATH=str(stub))
            proc = subprocess.run(
                [sys.executable, "scanner.py", "--no-dashboard",
                 "--ledger", str(ledger),
                 "--audit-log", str(Path(folder) / "audit.jsonl"),
                 "--risk-state", str(Path(folder) / "risk.json")],
                cwd=tree, env=env, capture_output=True, text=True,
                timeout=120)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("left untouched", proc.stdout)
            self.assertIn("pre_migration", proc.stdout)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertEqual(ledger.read_bytes(), before)

    def test_database_error_chain_detection(self):
        import sqlite3
        from app_paths import database_error_in_chain
        self.assertTrue(database_error_in_chain(
            sqlite3.DatabaseError("file is not a database")))
        try:
            try:
                raise sqlite3.DatabaseError("file is not a database")
            except sqlite3.DatabaseError as inner:
                raise RuntimeError("startup blocked") from inner
        except RuntimeError as wrapped:
            self.assertTrue(database_error_in_chain(wrapped))
        self.assertFalse(database_error_in_chain(RuntimeError("other")))


if __name__ == "__main__":
    unittest.main()
