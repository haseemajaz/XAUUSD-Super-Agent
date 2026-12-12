"""v2.5.151 Bundle D — MetaTrader5 pin installability.

The pin was 5.0.45, which ships only cp36-cp311 win_amd64 wheels
(and no sdist), while SETUP_WINDOWS.bat has required 64-bit Python
3.12 since v2.5.145 — so `pip install -r requirements.txt` could
not install it at all on a clean Windows Python 3.12 machine.
5.0.6231 ships a cp312 win_amd64 wheel. The bump is
installability-driven only: the new pin is NOT yet accepted on
Windows, and the WINDOWS_MT5_SMOKE.md checklist remains the
acceptance gate, unchanged.

Headless verification behind this bundle (2026-12-11): PyPI file
lists for both versions, plus inspection of the downloaded
5.0.6231 cp312 wheel in scratch (never installed — it is
win_amd64-only). Every mt5.* name this codebase uses is present
in that wheel: the constants in MetaTrader5/__init__.py
(TIMEFRAME_*, COPY_TICKS_ALL) and the functions exported by its
_core extension (initialize — including the path/login kwargs —
shutdown, last_error, terminal_info, account_info, symbol_select,
symbol_info, symbol_info_tick, copy_rates_from_pos,
copy_ticks_range). That proves name/signature presence only; it
cannot prove runtime behaviour against a real terminal, which is
exactly what the Windows smoke still gates.

Safety boundary: the bump adds no execution path. The used
surface is pinned below to the read-only allowlist, and no
order/trade call name appears in any production module.

v2.5.152 Bundle A (audit L2, deliberate logged guard change):
the production scan is recursive — patterns/ is production, so
a top-level-only glob let patterns/evil.py import MetaTrader5
unseen — and getattr(mt5, ...)/getattr(MetaTrader5, ...)
constructions fail the guard, since getattr(mt5, "order_"+"send")
evaded the attribute scan. Non-production trees (tests,
archive, data, logs, docs, static, caches) are excluded.
"""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# The complete mt5.* surface used by production code (mt5_feed.py
# is the only module that imports MetaTrader5). Verified present
# in the 5.0.6231 cp312 wheel as described above. Growing this set
# requires re-verifying against the pinned wheel — and any
# order/trade name must never join it (research-only boundary).
USED_MT5_SURFACE = {
    "TIMEFRAME_M1", "TIMEFRAME_M5", "TIMEFRAME_M15",
    "TIMEFRAME_M30", "TIMEFRAME_H1", "TIMEFRAME_H4",
    "TIMEFRAME_D1", "TIMEFRAME_W1", "COPY_TICKS_ALL",
    "initialize", "shutdown", "last_error", "terminal_info",
    "account_info", "symbol_select", "symbol_info",
    "symbol_info_tick", "copy_rates_from_pos", "copy_ticks_range",
}

FORBIDDEN_TRADE_NAMES = (
    "order_send", "order_check", "positions_get", "orders_get",
    "TRADE_ACTION", ".Buy(", ".Sell(", ".Close(",
)

# Directories under the app root that are not production code.
# Everything else recursive is production — patterns/ included.
NON_PRODUCTION_DIRS = {
    "tests", "archive", "__pycache__", "data", "logs", "docs",
    "HELPING_DOCS", "static", "node_modules", ".git",
}


def production_py_files():
    return sorted(
        path for path in ROOT.rglob("*.py")
        if not NON_PRODUCTION_DIRS.intersection(
            path.relative_to(ROOT).parts[:-1]))


class TestMetaTrader5Pin(unittest.TestCase):
    def test_pin_is_cp312_installable_version_with_win32_marker(self):
        req = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn(
            'MetaTrader5==5.0.6231; sys_platform == "win32"', req)
        self.assertNotIn("MetaTrader5==5.0.45", req)

    def test_requirements_comment_is_honest_about_acceptance(self):
        req = " ".join(
            (ROOT / "requirements.txt").read_text(
                encoding="utf-8").replace("#", " ").split())
        # Installability-driven, not yet Windows-accepted.
        self.assertIn("cp312", req)
        self.assertIn("NOT yet accepted on Windows", req)
        self.assertIn("WINDOWS_MT5_SMOKE.md", req)

    def test_smoke_doc_names_new_pin_and_keeps_acceptance_gate(self):
        smoke = " ".join(
            (ROOT / "WINDOWS_MT5_SMOKE.md").read_text(
                encoding="utf-8").split())
        self.assertIn("5.0.6231", smoke)
        self.assertNotIn("deliberately lags", smoke)
        self.assertIn("not yet accepted", smoke)
        # The gate itself is unchanged: record pip show + terminal
        # build, DEMO only, no order placed.
        self.assertIn("pip show MetaTrader5", smoke)
        self.assertIn("No order of any kind is placed", smoke)


class TestUsedMt5Surface(unittest.TestCase):
    def test_production_scan_is_recursive_and_covers_patterns(self):
        files = production_py_files()
        relative = {str(path.relative_to(ROOT)) for path in files}
        self.assertIn("mt5_feed.py", relative)
        # patterns/ is production and must be inside the scan.
        self.assertTrue(any(name.startswith("patterns/")
                            for name in relative), relative)
        self.assertFalse(any(name.startswith(("tests/", "archive/"))
                             for name in relative), relative)

    def test_mt5_surface_is_exactly_the_readonly_allowlist(self):
        used = set()
        for path in production_py_files():
            tree = ast.parse(path.read_text(encoding="utf-8"))
            used |= {
                node.attr for node in ast.walk(tree)
                if isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id in ("mt5", "MetaTrader5")
            }
        self.assertEqual(used, USED_MT5_SURFACE)

    def test_only_mt5_feed_imports_metatrader5(self):
        importers = []
        for path in production_py_files():
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                modules = []
                if isinstance(node, ast.Import):
                    modules = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    modules = [node.module]
                if any(module == "MetaTrader5"
                       or module.startswith("MetaTrader5.")
                       for module in modules):
                    importers.append(str(path.relative_to(ROOT)))
        self.assertEqual(importers, ["mt5_feed.py"])

    def test_no_getattr_evasion_of_the_mt5_surface(self):
        # getattr(mt5, "order_" + "send") builds the forbidden
        # name at runtime and evades every attribute/text scan;
        # any getattr on the module object itself fails, whatever
        # name it asks for. getattr on tick/account/info objects
        # (mt5_feed.py) is unaffected.
        offenders = []
        for path in production_py_files():
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Name)
                        and node.func.id == "getattr"
                        and node.args
                        and isinstance(node.args[0], ast.Name)
                        and node.args[0].id in ("mt5", "MetaTrader5")):
                    offenders.append(
                        f"{path.relative_to(ROOT)}:{node.lineno}")
        self.assertEqual(offenders, [])

    def test_no_order_or_trade_call_anywhere_in_production(self):
        for path in production_py_files():
            source = path.read_text(encoding="utf-8")
            for name in FORBIDDEN_TRADE_NAMES:
                self.assertNotIn(
                    name, source,
                    f"{name} in {path.relative_to(ROOT)}")


if __name__ == "__main__":
    unittest.main()
