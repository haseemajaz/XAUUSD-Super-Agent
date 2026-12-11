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
"""
import ast
import re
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
    def test_mt5_feed_surface_is_exactly_the_readonly_allowlist(self):
        tree = ast.parse(
            (ROOT / "mt5_feed.py").read_text(encoding="utf-8"))
        used = {
            node.attr for node in ast.walk(tree)
            if isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and node.value.id == "mt5"
        }
        self.assertEqual(used, USED_MT5_SURFACE)

    def test_only_mt5_feed_imports_metatrader5(self):
        importers = []
        for path in sorted(ROOT.glob("*.py")):
            if re.search(r"^\s*(import MetaTrader5|from MetaTrader5)",
                         path.read_text(encoding="utf-8"),
                         re.MULTILINE):
                importers.append(path.name)
        self.assertEqual(importers, ["mt5_feed.py"])

    def test_no_order_or_trade_call_anywhere_in_production(self):
        for path in sorted(ROOT.glob("*.py")):
            source = path.read_text(encoding="utf-8")
            for name in FORBIDDEN_TRADE_NAMES:
                self.assertNotIn(name, source,
                                 f"{name} in {path.name}")


if __name__ == "__main__":
    unittest.main()
