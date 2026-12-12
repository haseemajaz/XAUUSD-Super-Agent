"""v2.5.152 Bundle D — browser-edition polish.

Audit sections 5d/6: the browser edition was already strong
(skip link, aria, reduced-motion, focus, demo labelling,
guard-pinned badge); the only gaps were no ``<noscript>``, no
meta description, and no theme-color. All three now live inside
the already-allowlisted ``browser_edition/index.html``, so the
Pages deploy set is unchanged (still exactly six files) and no
inline script is added, keeping the meta-CSP posture intact.

Pinned semantics: the noscript message is honest (the demo needs
JavaScript to fetch indicative prices; research-only, no trades /
signals / execution); the meta description says the same; the
theme-color values are media-scoped light/dark and equal the
``--bg`` tokens in style.css, so browser chrome matches the page
in both schemes. Repo-only files (pages.yml) do not ship in the
slim zip, so that class skips cleanly from an extracted package.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
BROWSER = REPO / "browser_edition"
INDEX = BROWSER / "index.html"
STYLE = BROWSER / "style.css"

EXPECTED_CSP = ("default-src 'none'; script-src 'self'; "
                "style-src 'self'; connect-src https://xaus.com; "
                "img-src 'self' data:; base-uri 'none'; "
                "form-action 'none'")


@unittest.skipUnless(INDEX.is_file(),
                     "browser edition not beside desktop tree")
class TestBrowserPolish(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = INDEX.read_text(encoding="utf-8")
        cls.style = STYLE.read_text(encoding="utf-8")

    def test_noscript_message_is_honest(self):
        match = re.search(r"<noscript>(.*?)</noscript>", self.index,
                          flags=re.DOTALL)
        self.assertIsNotNone(match, "<noscript> missing from index.html")
        text = re.sub(r"<[^>]+>", " ", match.group(1)).lower()
        for phrase in ("javascript is disabled", "needs javascript",
                       "indicative", "research-only", "no trades",
                       "signals", "execution"):
            self.assertIn(phrase, text)
        # Plain text only: no script or external reference inside.
        self.assertNotIn("<script", match.group(1))
        self.assertNotIn("http", match.group(1))
        # Styled with the existing notice class (no new CSS needed,
        # no inline style for the CSP to object to).
        self.assertIn('class="notice"', match.group(1))
        self.assertNotIn("style=", match.group(1))

    def test_meta_description_is_honest(self):
        match = re.search(r'<meta name="description" content="([^"]+)">',
                          self.index)
        self.assertIsNotNone(match, "meta description missing")
        text = match.group(1).lower()
        for phrase in ("research-only", "indicative", "xau/usd",
                       "no trades", "signals", "mt5", "execution"):
            self.assertIn(phrase, text)
        self.assertLessEqual(len(match.group(1)), 220)

    def test_theme_color_matches_bg_tokens_both_schemes(self):
        found = dict(re.findall(
            r'<meta name="theme-color" '
            r'media="\(prefers-color-scheme: (light|dark)\)" '
            r'content="(#[0-9a-f]{6})">', self.index))
        self.assertEqual(set(found), {"light", "dark"})
        # Light token from the base :root, dark from the dark-media
        # :root override; theme-color must equal --bg in each.
        light_bg = re.search(r":root\{[^}]*--bg:(#[0-9a-f]{6})",
                             self.style)
        dark_bg = re.search(
            r"@media\(prefers-color-scheme:dark\)\{:root\{[^}]*"
            r"--bg:(#[0-9a-f]{6})", self.style)
        self.assertIsNotNone(light_bg)
        self.assertIsNotNone(dark_bg)
        self.assertEqual(found["light"], light_bg.group(1))
        self.assertEqual(found["dark"], dark_bg.group(1))
        self.assertNotEqual(found["light"], found["dark"])
        # Exactly the two media-scoped tags; no unscoped fallback
        # that would fight the color-scheme declaration.
        self.assertEqual(self.index.count('name="theme-color"'), 2)
        self.assertIn('<meta name="color-scheme" '
                      'content="light dark">', self.index)

    def test_no_inline_script_and_csp_unchanged(self):
        # Every script tag loads an external file; Bundle D added
        # no inline script, so script-src 'self' still suffices.
        for tag in re.findall(r"<script[^>]*>", self.index):
            self.assertIn('src="', tag)
        match = re.search(
            r'<meta http-equiv="Content-Security-Policy" '
            r'content="([^"]+)">', self.index)
        self.assertIsNotNone(match, "meta CSP missing from index.html")
        self.assertEqual(match.group(1), EXPECTED_CSP)
        self.assertNotIn("unsafe-inline", match.group(1))


@unittest.skipUnless((REPO / ".github" / "workflows" /
                      "pages.yml").is_file(),
                     "repo layout only (pages.yml not in slim zip)")
class TestPagesAllowlistUnchanged(unittest.TestCase):
    def test_allowlist_still_exactly_six_files(self):
        pages = (REPO / ".github" / "workflows" /
                 "pages.yml").read_text(encoding="utf-8")
        staged = re.findall(r"^\s+cp (\S+) _site/(\S+)$", pages,
                            flags=re.MULTILINE)
        # The polish is inside the already-allowlisted index.html;
        # the staged set must not grow or shrink.
        self.assertEqual({dest for _, dest in staged}, {
            "index.html", "style.css", "app.js", "research_core.js",
            "chart.umd.js", "CHARTJS_LICENSE.txt",
        })
        self.assertEqual(len(staged), 6)
        self.assertIn('test "$(find _site -type f | wc -l)" -eq 6',
                      pages)


if __name__ == "__main__":
    unittest.main()
