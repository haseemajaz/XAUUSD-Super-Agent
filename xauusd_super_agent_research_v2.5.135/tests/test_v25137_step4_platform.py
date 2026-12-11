"""v2.5.137 Step 4 — platform finish regressions.

Covers: extraction II (no inline style/script left in the three pages,
extracted assets linked after tokens.css), the static cache policy,
the token alias purge + fallback fix, the browser-edition --accent
rename, the extended ruff gate, and the logging conversion counts.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WRAPPER = ROOT.parent
ALIASES = ["--bg0", "--bg1", "--bg2", "--bg3", "--bg4", "--bdr", "--bdr2",
           "--white", "--muted2", "--fu", "--font-ui", "--font-hud",
           "--font-mono", "--green2", "--red2", "--g3", "--r3", "--b2",
           "--gd3", "--c2", "--p2", "--r2"]


class ExtractionTests(unittest.TestCase):
    def test_no_inline_style_or_script(self):
        for page in ("backtest.html", "radar.html", "xau_terminal.html"):
            html = (ROOT / page).read_text(encoding="utf-8")
            self.assertNotIn("<style", html, page)
            for m in re.finditer(r"<script([^>]*)>", html):
                self.assertIn("src=", m.group(1), page)

    def test_extracted_assets_exist_and_linked(self):
        pairs = [("backtest.html", "backtest_page.css"), ("backtest.html", "backtest_page.js"),
                 ("radar.html", "radar_page.css"), ("radar.html", "radar_page.js"),
                 ("xau_terminal.html", "terminal_page.css")]
        for page, asset in pairs:
            self.assertTrue((ROOT / "static" / asset).is_file(), asset)
            self.assertIn(f"/static/{asset}", (ROOT / page).read_text(encoding="utf-8"))

    def test_static_cache_policy(self):
        src = (ROOT / "server.py").read_text(encoding="utf-8")
        self.assertIn('request.path.startswith("/static/")', src)
        self.assertIn('"public, max-age=300, must-revalidate"', src)


class TokenTests(unittest.TestCase):
    def test_no_alias_uses_anywhere(self):
        files = list(ROOT.glob("*.html")) + list((ROOT / "static").glob("*.css")) \
            + list((ROOT / "static").glob("*.js"))
        for f in files:
            text = f.read_text(encoding="utf-8", errors="replace")
            for alias in ALIASES:
                self.assertIsNone(
                    re.search(r"var\(" + re.escape(alias) + r"(?=[,)])", text),
                    f"{alias} still used in {f.name}")

    def test_no_alias_definitions(self):
        tokens = (ROOT / "static" / "tokens.css").read_text(encoding="utf-8")
        self.assertNotIn(":root{--fallback", tokens)
        self.assertIn(":root:not([data-theme]){--bg:#f3f5f7", tokens)
        refresh = (ROOT / "static" / "dashboard_refresh.css").read_text(encoding="utf-8")
        self.assertNotIn("--bg0:", refresh)

    def test_browser_accent_rename(self):
        css = (WRAPPER / "browser_edition" / "style.css").read_text(encoding="utf-8")
        self.assertIn("--accent:#155fc4", css)
        self.assertNotIn("--green:", css)
        self.assertNotIn("var(--green)", css)


class LoggingAndGateTests(unittest.TestCase):
    def test_print_counts_reduced(self):
        server = (ROOT / "server.py").read_text(encoding="utf-8")
        scanner = (ROOT / "scanner.py").read_text(encoding="utf-8")
        self.assertLessEqual(server.count("print("), 17)
        self.assertLessEqual(scanner.count("print("), 22)
        self.assertIn('log = logging.getLogger("xauusd.scanner")', scanner)

    def test_scope_builder_exists(self):
        sb = (ROOT / "tests" / "scope_builder.py").read_text(encoding="utf-8")
        self.assertIn("def base_scope", sb)
        self.assertIn("def merge_scope", sb)

    def test_ruff_gate_extended_and_pinned(self):
        gate = (ROOT / "check_lint.py").read_text(encoding="utf-8")
        self.assertIn("browser_edition", gate)
        self.assertTrue((WRAPPER / "browser_edition" / "ruff.toml").is_file())
        dev = (ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
        self.assertIn("ruff==0.17.7", dev)
        serve = (WRAPPER / "browser_edition" / "serve_browser.py").read_text(encoding="utf-8")
        self.assertIn("except (webbrowser.Error, OSError):", serve)


if __name__ == "__main__":
    unittest.main()
