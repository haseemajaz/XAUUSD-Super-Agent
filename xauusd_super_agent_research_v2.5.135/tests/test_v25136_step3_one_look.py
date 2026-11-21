"""v2.5.136 Step 3 (One Look) regression tests: canonical tokens,
extracted page assets, browser-edition unification, DOCS a11y."""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
WRAPPER = ROOT.parent
STATIC = ROOT / "static"


def read(path):
    return path.read_text(encoding="utf-8")


class TestCanonicalTokens(unittest.TestCase):
    def test_tokens_file_defines_canonical_set(self):
        tokens = read(STATIC / "tokens.css")
        for name in ("--bg:", "--panel:", "--text:", "--muted:",
                     "--blue:", "--green:", "--gold:", "--fh:", "--fm:"):
            self.assertIn(name, tokens)
        self.assertIn('[data-theme="light"]', tokens)
        self.assertIn('[data-theme="dark"]', tokens)

    def test_workspace_ui_no_longer_defines_token_values(self):
        css = read(STATIC / "workspace_ui.css")
        self.assertNotIn("--bg:#171b21", css)
        self.assertNotIn("--bg:#f3f5f7", css)
        self.assertIn("tokens.css", css)

    def test_dashboard_refresh_uses_aliases_not_hex_tokens(self):
        css = read(STATIC / "dashboard_refresh.css")
        self.assertNotIn("--bg0:#f4f5f7", css)
        self.assertNotIn("prefers-color-scheme:dark", css.split("*/", 1)[-1]
                         if "*/" in css else css)
        self.assertIn("background:var(--bg)", css)
        self.assertNotIn("--bg0:", css)

    def test_all_pages_link_tokens_first(self):
        for page in ("dashboard.html", "xau_terminal.html",
                     "backtest.html", "radar.html"):
            html = read(ROOT / page)
            first = re.search(r'href="/static/([^"]+\.css)"', html)
            self.assertEqual(first.group(1), "tokens.css", page)


class TestExtractedPageAssets(unittest.TestCase):
    def test_dashboard_has_no_inline_style_or_script(self):
        html = read(ROOT / "dashboard.html")
        self.assertNotIn("<style>", html)
        self.assertIsNone(re.search(r"<script>(?!</script>)", html))
        self.assertIn("/static/dashboard_page.css", html)
        self.assertIn("/static/dashboard_page.js", html)
        self.assertGreater((STATIC / "dashboard_page.js").stat().st_size,
                           90000)
        self.assertGreater((STATIC / "dashboard_page.css").stat().st_size,
                           30000)

    def test_terminal_script_extracted(self):
        html = read(ROOT / "xau_terminal.html")
        self.assertIn("/static/terminal_page.js", html)
        self.assertGreater((STATIC / "terminal_page.js").stat().st_size,
                           50000)


class TestBrowserEditionUnification(unittest.TestCase):
    def test_browser_palette_matches_desktop_tokens(self):
        css = read(WRAPPER / "browser_edition" / "style.css")
        self.assertNotIn("Georgia", css)
        self.assertNotIn("#f7f6f2", css)
        self.assertNotIn("#204d36", css)
        self.assertIn("--bg:#f3f5f7", css)
        self.assertIn("--bg:#171b21", css)
        self.assertIn("--accent:#155fc4", css)

    def test_browser_chart_colours_match(self):
        js = read(WRAPPER / "browser_edition" / "app.js")
        self.assertIn("#155fc4", js)
        self.assertNotIn("#477f5b", js)


class TestDocsAccessibility(unittest.TestCase):
    def test_docs_has_skip_link_and_labelled_nav(self):
        html = read(ROOT / "DOCS.html")
        self.assertIn('class="skip-link" href="#content"', html)
        self.assertIn('aria-label="Documentation sections"', html)
        self.assertIn('<main id="content">', html)


if __name__ == "__main__":
    unittest.main()
