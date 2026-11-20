"""v2.5.136 Step 1 regression tests: archive policy, retired dashboard,
scripted release builder output."""
import hashlib
import pathlib
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestArchivePolicy(unittest.TestCase):
    def test_policy_and_changelog_exist(self):
        self.assertTrue((ROOT / "ARCHIVE_POLICY.md").exists())
        self.assertTrue((ROOT / "CHANGELOG.md").exists())

    def test_historical_files_live_in_archive(self):
        self.assertTrue((ROOT / "archive" / "CHANGELOG_v2.5.135.md").exists())
        self.assertTrue(
            (ROOT / "archive" / "START_HERE_v2.5.135.md").exists())
        self.assertFalse((ROOT / "CHANGELOG_v2.5.135.md").exists())

    def test_dashboard_retired_to_archive_legacy(self):
        self.assertFalse((ROOT / "dashboard.py").exists())
        retired = ROOT / "archive" / "legacy" / "dashboard.py"
        self.assertTrue(retired.exists())
        self.assertIn("TerminalDashboard", retired.read_text(
            encoding="utf-8"))


class TestReleaseBuilder(unittest.TestCase):
    def test_builder_produces_slim_verified_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "release.zip"
            proc = subprocess.run(
                [sys.executable, str(ROOT / "build_release.py"),
                 "--skip-tests", "--output", str(out)],
                capture_output=True, text=True, timeout=300)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertLess(out.stat().st_size, 8 * 1024 * 1024)
            with zipfile.ZipFile(out) as zf:
                names = zf.namelist()
                self.assertEqual(len(names), len(set(names)))
                joined = "\n".join(names)
                self.assertNotIn("HELPING_DOCS", joined)
                self.assertNotIn("/archive/", joined)
                self.assertNotIn("validation_previews", joined)
                self.assertIn("browser_edition/chart.umd.js", joined)
                self.assertIn("browser_edition/index.html", joined)
                root_manifest = next(
                    n for n in names if n.endswith("/SHA256SUMS.txt"))
                prefix = root_manifest[: -len("SHA256SUMS.txt")]
                checked = 0
                for line in zf.read(root_manifest).decode().splitlines():
                    digest, rel = line.split("  ", 1)
                    actual = hashlib.sha256(
                        zf.read(prefix + rel)).hexdigest()
                    self.assertEqual(actual, digest, rel)
                    checked += 1
                self.assertGreater(checked, 300)


if __name__ == "__main__":
    unittest.main()
