"""v2.5.149 Bundle B — GitHub presentation.

The repository went public 2026-12-10; the front page was pure text
with no CI badge, no screenshot, no release link, and there were no
community files. These guards pin the presentation contract:
badge points at this repo's ci.yml workflow, the screenshot is a
tracked file captioned as synthetic demo data (never presented as a
live price), the release link is present, SECURITY.md restates the
boundary and the never-paste-secrets rule, and the prepared social
preview is exactly 1280x640 for the owner's Settings upload.

Root-level community files do not ship in the slim zip, so the
suite skips cleanly when run from an extracted package (no root
README there) instead of failing on absent GitHub-only files.
"""
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
README = REPO / "README.md"
SCREENSHOT = "validation_previews/refresh_revision/dark-1280-fresh.png"


@unittest.skipUnless(README.is_file(),
                     "repo layout only (root README not in slim zip)")
class TestGitHubPresentation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.readme = README.read_text(encoding="utf-8")

    def test_ci_badge_points_at_this_repo_workflow(self):
        self.assertIn(
            "https://github.com/haseemajaz/XAUUSD-Super-Agent/actions/"
            "workflows/ci.yml/badge.svg", self.readme)
        self.assertTrue((REPO / ".github" / "workflows" / "ci.yml").is_file())

    def test_screenshot_tracked_and_captioned_synthetic(self):
        self.assertIn(f"]({SCREENSHOT})", self.readme)
        self.assertTrue((REPO / SCREENSHOT).is_file())
        caption_at = self.readme.index(SCREENSHOT)
        caption = self.readme[caption_at:caption_at + 600].lower()
        self.assertIn("synthetic", caption)
        self.assertIn("not a market", caption)

    def test_release_link_and_boundary_intact(self):
        self.assertIn(
            "https://github.com/haseemajaz/XAUUSD-Super-Agent/releases/latest",
            self.readme)
        self.assertIn("no trade-execution path", self.readme)
        self.assertIn("not yet been executed", self.readme)

    def test_security_md_boundary_and_secrets_rule(self):
        text = (REPO / "SECURITY.md").read_text(encoding="utf-8")
        self.assertIn("no trade-execution path", text)
        self.assertIn("execution_enabled", text)
        self.assertIn("Never paste secrets", text)
        self.assertIn("off by default", text)

    def test_social_preview_is_1280x640_png(self):
        data = (REPO / ".github" / "social-preview.png").read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        width, height = struct.unpack(">II", data[16:24])
        self.assertEqual((width, height), (1280, 640))


if __name__ == "__main__":
    unittest.main()
