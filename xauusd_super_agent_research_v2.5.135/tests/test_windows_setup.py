import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class WindowsSetupTests(unittest.TestCase):
    def test_setup_does_not_self_upgrade_active_pip(self):
        setup = (ROOT / "SETUP_WINDOWS.bat").read_text(encoding="utf-8")
        self.assertNotIn("pip install --upgrade pip", setup)
        self.assertIn("-m pip --version", setup)
        self.assertIn("site-packages\\~ip*", setup)
        self.assertIn("INSTALL_TRY", setup)
        self.assertIn("-m pip check", setup)

    def test_repair_script_only_rebuilds_private_environment(self):
        repair = (
            ROOT / "REPAIR_WINDOWS_ENVIRONMENT.bat"
        ).read_text(encoding="utf-8")
        self.assertIn('rmdir /s /q ".venv"', repair)
        self.assertIn("call SETUP_WINDOWS.bat", repair)
        self.assertNotIn("rmdir /s /q data", repair.lower())


if __name__ == "__main__":
    unittest.main()