"""v2.5.136 Step 5 regression tests: Playwright harness setup + smoke doc."""
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
WRAPPER = ROOT.parent


class TestPlaywrightSetup(unittest.TestCase):
    def test_package_json_pins_playwright(self):
        pkg = json.loads((WRAPPER / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(pkg["devDependencies"]["playwright"], "1.49.1")
        self.assertIn("test:browser", pkg["scripts"])

    def test_runner_exists_and_documents_prerequisites(self):
        runner = (WRAPPER / "tools" / "run_playwright_suites.cjs").read_text(encoding="utf-8")
        self.assertIn("CHROMIUM_PATH", runner)
        self.assertIn("8766", runner)

    def test_readme_documents_one_command_and_not_run_status(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("npm run test:browser", readme)
        self.assertIn("NOT run", readme)


class TestSmokeChecklist(unittest.TestCase):
    def test_smoke_doc_covers_manual_gate(self):
        doc = (ROOT / "WINDOWS_MT5_SMOKE.md").read_text(encoding="utf-8")
        for needle in ("DEMO", "Execution disabled", "execution_enabled: false",
                       "Ctrl+C", "pip-audit"):
            self.assertIn(needle, doc)


if __name__ == "__main__":
    unittest.main()
