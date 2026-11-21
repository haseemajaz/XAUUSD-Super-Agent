"""v2.5.138 Bundle B — one look, actually.

Guards the audit's V1/V3/V4/V5 fixes:
- tokens.css is the ONLY token-definition site (no :root blocks in any
  page/component stylesheet — the v2.5.137 purge removed alias *uses*;
  this bundle removed the parallel *definitions*);
- no sub-11px font-size anywhere in static CSS/JS or the page HTML;
- the dashboard's legacy inline-styled second nav is gone and no page
  carries an inline <style> block;
- chart/canvas colours are read from tokens, not hard-coded hex.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"
PAGES = ["dashboard.html", "backtest.html", "radar.html", "xau_terminal.html", "DOCS.html"]
FONT_RE = re.compile(r"font-size:\s*(\d+(?:\.\d+)?)px")


# Explicit allowlist of genuinely page-local custom properties that are
# NOT design tokens: component state variables with no palette meaning.
# Anything else belongs in tokens.css.
PAGE_LOCAL_PROPERTIES = {
    # radar progress ring: --p is the ring's fill percentage, written by
    # radar_page.js at runtime; it has no theme/palette value.
    "radar_page.css": {"--p"},
}


class TokenDefinitionTests(unittest.TestCase):
    def test_tokens_css_is_the_only_definition_site(self):
        for css in sorted(STATIC.glob("*.css")):
            if css.name == "tokens.css":
                continue
            text = css.read_text()
            self.assertNotIn(":root", text, css.name)
            # No custom-property definitions outside var() consumption,
            # beyond the explicitly allowlisted page-local state vars.
            allowed = PAGE_LOCAL_PROPERTIES.get(css.name, set())
            definitions = {d[:-1] for d in re.findall(r"(?<![\w-])--[a-z0-9-]+\s*:", text)}
            self.assertLessEqual(definitions, allowed,
                                 f"{css.name}: {sorted(definitions - allowed)}")

    def test_tokens_css_still_defines_the_palette(self):
        text = (STATIC / "tokens.css").read_text()
        for name in ("--bg", "--panel", "--text", "--muted", "--gold", "--green", "--red"):
            self.assertIn(name + ":", text)


class FontFloorTests(unittest.TestCase):
    def _assert_floor(self, path):
        for m in FONT_RE.finditer(path.read_text()):
            self.assertGreaterEqual(float(m.group(1)), 11,
                                    f"{path.name}: font-size {m.group(1)}px below the 11px floor")

    def test_static_css_and_js_meet_the_floor(self):
        for path in sorted(STATIC.glob("*.css")) + sorted(STATIC.glob("*.js")):
            self._assert_floor(path)

    def test_pages_meet_the_floor(self):
        for name in PAGES:
            self._assert_floor(ROOT / name)

    def test_preliminary_badge_meets_the_floor(self):
        for name in ("dashboard_page.css", "backtest_page.css"):
            text = (STATIC / name).read_text()
            block = re.search(r"\.bt-sample-badge\{([^}]*)\}", text)
            self.assertIsNotNone(block, name)
            self.assertIn("font-size:11px", block.group(1), name)


class ChromeTests(unittest.TestCase):
    def test_dashboard_has_one_nav(self):
        html = (ROOT / "dashboard.html").read_text()
        self.assertNotIn("workspace-links", html)
        self.assertNotIn("onmouseover", html)
        self.assertEqual(html.count('class="ws-nav"'), 1)

    def test_no_inline_style_blocks_in_pages(self):
        for name in PAGES:
            self.assertNotIn("<style", (ROOT / name).read_text(), name)

    def test_docs_style_is_external(self):
        self.assertTrue((STATIC / "docs_page.css").exists())
        self.assertIn("docs_page.css", (ROOT / "DOCS.html").read_text())


class ChartColourTests(unittest.TestCase):
    def test_backtest_charts_read_tokens(self):
        js = (STATIC / "backtest_page.js").read_text()
        self.assertIn("tok('--gold'", js)
        self.assertNotIn("borderColor:'#f0b429'", js)
        self.assertNotIn("borderColor:'#00e096'", js)

    def test_dashboard_charts_read_tokens(self):
        js = (STATIC / "dashboard_page.js").read_text()
        self.assertIn("tokenColor(", js)
        self.assertNotIn("borderColor: '#f0b429'", js)
        self.assertNotIn('"#9a6aef","21"', js)

    def test_terminal_crosshair_reads_tokens(self):
        js = (STATIC / "terminal_page.js").read_text()
        self.assertNotIn("c.strokeStyle='#5d6875'", js)
        self.assertIn("getPropertyValue('--line2')", js)


if __name__ == "__main__":
    unittest.main()
