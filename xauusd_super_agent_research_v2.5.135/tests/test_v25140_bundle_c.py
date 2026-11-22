"""v2.5.140 Bundle C — housekeeping, decided (audit T5 + V2).

T5 decision (option ii): the per-release test-file layout is formally
accepted as permanent. The decision + rationale are written into
tests/INDEX.md (and the v2.5.140 CHANGELOG entry); the incremental
migration language is removed from the docs. These tests pin the
decision's presence and the absence of the retired plan language.

V2: backtest_page.js's inline style= attributes are under the same
scan-cap regime as the other files (test_v25139_bundle_d caps the
HTML pages + dashboard_page.js): the six static ones migrated to
utility classes in backtest_page.css; the six remaining are
data-driven colours/widths and are capped at 6.
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"


class ConsolidationDecisionTests(unittest.TestCase):
    def test_decision_recorded_in_index(self):
        index = (ROOT / "tests" / "INDEX.md").read_text()
        self.assertIn("Consolidation decision (v2.5.140, FINAL", index)
        self.assertIn("permanent", index)
        self.assertIn("no further", index.lower())

    def test_migration_plan_language_removed(self):
        index = (ROOT / "tests" / "INDEX.md").read_text()
        for phrase in ("The safe consolidation path is",
                       "Incremental plan: move harness CLASSES next",
                       "one subsystem at a time with\nthe full suite green"):
            self.assertNotIn(phrase, index)


class BacktestInlineStyleCapTests(unittest.TestCase):
    def test_backtest_js_inline_style_cap(self):
        count = (STATIC / "backtest_page.js").read_text().count('style="')
        self.assertLessEqual(count, 6)

    def test_remaining_backtest_styles_are_dynamic(self):
        # Every surviving style= interpolates a data-driven value
        # (colour or width computed from the row being rendered).
        text = (STATIC / "backtest_page.js").read_text()
        import re
        for match in re.findall(r'style="[^"]*"', text):
            self.assertIn("${", match, match)

    def test_migrated_utilities_defined(self):
        css = (STATIC / "backtest_page.css").read_text()
        for cls in (".u-text", ".u-dim", ".u-empty-cell",
                    ".rpill-best", ".rpill-avoid"):
            self.assertIn(cls, css)
        js = (STATIC / "backtest_page.js").read_text()
        for cls in ("u-text", "u-dim", "u-empty-cell",
                    "rpill-best", "rpill-avoid", "rbest u-red"):
            self.assertIn(cls, js)


if __name__ == "__main__":
    unittest.main()
