"""v2.5.136 Step 4 regression tests: ruff gate, logging, test index,
breakpoint scale and the single vendored Chart.js."""
import pathlib
import re
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
WRAPPER = ROOT.parent


class TestRuffGate(unittest.TestCase):
    def test_ruff_config_and_check_script_exist(self):
        self.assertTrue((ROOT / "ruff.toml").exists())
        self.assertTrue((ROOT / "check_lint.py").exists())
        config = (ROOT / "ruff.toml").read_text(encoding="utf-8")
        self.assertIn('"E9", "F"', config)

    def test_ruff_gate_is_clean(self):
        proc = subprocess.run(
            [sys.executable, "-m", "ruff", "check", "."],
            cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


class TestStructuredLogging(unittest.TestCase):
    def test_server_and_scanner_use_logging(self):
        server = (ROOT / "server.py").read_text(encoding="utf-8")
        self.assertIn("logging.getLogger", server)
        for name in ("server.py", "scanner.py"):
            source = (ROOT / name).read_text(encoding="utf-8")
            self.assertIn("logging.basicConfig", source)

    def test_logging_adopted_where_scope_allows(self):
        # Module-level and normally-imported code uses logging. The scan
        # loops themselves are exec-extracted by the suite's harnesses with
        # a fixed global surface, so their diagnostics keep print() — see
        # the v2.5.136 implementation report, Step 4 (bounded item).
        server = (ROOT / "server.py").read_text(encoding="utf-8")
        self.assertIn('log.warning(f"[DB] Warning:', server)
        self.assertIn("logging.getLogger", server)


class TestTestIndex(unittest.TestCase):
    def test_index_covers_every_test_module(self):
        index = (ROOT / "tests" / "INDEX.md").read_text(encoding="utf-8")
        modules = [p.name for p in (ROOT / "tests").glob("test_*.py")]
        self.assertGreater(len(modules), 150)
        for name in modules:
            self.assertIn(name, index)


class TestBreakpointScale(unittest.TestCase):
    CANONICAL = {"350px", "480px", "650px", "760px", "850px",
                 "1100px", "1101px", "1250px"}

    def test_media_queries_use_canonical_scale(self):
        files = list(ROOT.glob("*.html")) + list((ROOT / "static").glob("*.css"))
        files.append(WRAPPER / "browser_edition" / "style.css")
        found = set()
        for path in files:
            for match in re.finditer(r"@media[^{]*", path.read_text(encoding="utf-8")):
                found.update(re.findall(r"\d+px", match.group(0)))
        self.assertTrue(found <= self.CANONICAL,
                        f"non-canonical breakpoints: {found - self.CANONICAL}")


class TestSingleVendoredChartJs(unittest.TestCase):
    def test_browser_edition_has_no_duplicate_copy(self):
        self.assertFalse((WRAPPER / "browser_edition" / "chart.umd.js").exists())
        self.assertTrue((ROOT / "static" / "vendor" / "chart.umd.js").exists())
        self.assertTrue((WRAPPER / "browser_edition" / "VENDOR.md").exists())

    def test_dev_server_falls_back_to_canonical_copy(self):
        source = (WRAPPER / "browser_edition" / "serve_browser.py").read_text(encoding="utf-8")
        self.assertIn("static/vendor/chart.umd.js", source)


if __name__ == "__main__":
    unittest.main()
