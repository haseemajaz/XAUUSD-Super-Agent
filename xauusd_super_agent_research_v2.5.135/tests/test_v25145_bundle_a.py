"""v2.5.145 Bundle A — setup Python floor honesty (audit F1).

SETUP_WINDOWS.bat accepted a 64-bit Python 3.11 as a fallback, but
the pinned numpy 2.5.5 / scipy 1.18.1 declare requires_python
>=3.12: on a 3.11-only machine setup created the venv, its own
`pip install -r requirements.txt` could not resolve, retried three
times and exited with a generic failure that never named the cause
setup itself had accepted. Setup now requires 3.12 up front, and
its not-found / error text says so at the point of detection.

These guards are static on purpose: the test environment has no
Windows and no Python 3.11 interpreter, so the batch file cannot
be executed here. The invariant pinned is the textual/structural
one the audit proved from PyPI metadata + control flow — setup
must never again accept a runtime the pinned requirements cannot
install on.

Ride-alongs (audit §3.6 Info items): the browser edition page's
desktop badge names the current desktop version, and the browser
README no longer cites a report file that is absent from the
shipped package.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT.parent  # wrapper: project folder + browser_edition/
SETUP_BAT = ROOT / "SETUP_WINDOWS.bat"
REQUIREMENTS = ROOT / "requirements.txt"
BROWSER_INDEX = PACKAGE / "browser_edition" / "index.html"
BROWSER_README = PACKAGE / "browser_edition" / "README.md"


class SetupPythonFloorTests(unittest.TestCase):
    def setUp(self):
        self.bat = SETUP_BAT.read_text(encoding="utf-8")

    def test_no_python_311_acceptance_anywhere(self):
        self.assertNotIn("3.11", self.bat)
        self.assertNotIn("(3,11)", self.bat)
        self.assertNotIn("py -3.11", self.bat)

    def test_every_accepted_version_is_312(self):
        accepted = set(re.findall(r"\(3,(\d+)\)", self.bat))
        self.assertEqual(accepted, {"12"})
        probes = set(re.findall(r"py -3\.(\d+)", self.bat))
        self.assertEqual(probes, {"12"})

    def test_not_found_and_error_text_name_312(self):
        self.assertIn("64-bit Python 3.12 is required", self.bat)
        self.assertNotIn("3.11 or 3.12", self.bat)

    def test_floor_matches_the_pinned_requirements(self):
        # The packages whose PyPI requires_python floor (>=3.12)
        # motivates this guard must still be the pinned ones; if
        # the pins change, this test forces a fresh look at the
        # setup floor instead of a silent drift between the two.
        req = REQUIREMENTS.read_text(encoding="utf-8")
        self.assertIn("numpy==2.5.5", req)
        self.assertIn("scipy==1.18.1", req)


class BrowserInfoRideAlongTests(unittest.TestCase):
    def test_desktop_badge_names_current_version(self):
        import build_info
        html = BROWSER_INDEX.read_text(encoding="utf-8")
        self.assertIn(f"<strong>v{build_info.VERSION}</strong>", html)

    def test_browser_readme_has_no_dangling_report_citation(self):
        readme = BROWSER_README.read_text(encoding="utf-8")
        self.assertNotIn("HOST_ACCESS_SECURITY_REPORT", readme)


if __name__ == "__main__":
    unittest.main()
