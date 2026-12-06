"""v2.5.147 Bundle A — the FE4 recipe's copy instruction (audit F1).

The v2.5.147 audit found the multi-instance recipe's "copy the
whole project folder" one level too small for a zip user: copying
only the inner versioned project folder leaves doctor_cli's docs
check failing, because that check resolves serve_browser.py via
root.parent / "browser_edition" — a sibling that exists only in
the full extracted-package layout.

The fix is docs-only (the audit graded the wording, not doctor's
check): the recipe now instructs copying the WHOLE extracted
package folder. These tests pin the two sides of that contract
together so they cannot silently diverge again:

- the recipe names the whole extracted package, the browser
  edition sibling, and the project folder inside each copy as
  the place SETUP / launch happen;
- doctor's layout expectation (the sibling resolution) is still
  the one the recipe describes — pinned in source and exercised
  behaviourally against both layouts: the full package layout
  passes the docs check, the inner-folder-only layout fails it,
  which is exactly the trap the corrected sentence warns about;
- the recipe also carries the audit's calendar-seeding clause
  (a fresh copy ships only news_calendar.example.csv).
"""
import tempfile
import unittest
from pathlib import Path

import doctor_cli

ROOT = Path(__file__).resolve().parents[1]


def _docs_section():
    docs = (ROOT / "DOCS.html").read_text(encoding="utf-8")
    start = docs.index('id="multi-instance"')
    return docs[start:docs.index("</section>", start)]


class RecipeCopyInstructionTests(unittest.TestCase):
    def test_recipe_names_the_whole_extracted_package(self):
        section = _docs_section()
        self.assertIn("whole extracted package folder", section)
        # Both halves of the layout the instruction refers to.
        self.assertIn("browser_edition", section)
        self.assertIn("xauusd_super_agent_research_v2.5.135", section)
        # SETUP / launch happen in the project folder inside the copy.
        self.assertIn("run SETUP and launch from the project folder "
                      "inside each copy", section)
        # The failure mode the sentence now warns about, named.
        self.assertIn("Copying only the inner project folder", section)
        self.assertIn("docs check fails on such a copy", section)

    def test_recipe_no_longer_says_copy_the_project_folder(self):
        section = _docs_section()
        self.assertNotIn("Copy the whole project folder", section)

    def test_recipe_calendar_seeding_clause(self):
        section = _docs_section()
        self.assertIn("news_calendar.example.csv", section)
        self.assertIn("seed the per-instance calendar file from it",
                      section)


class DoctorLayoutContractTests(unittest.TestCase):
    def test_doctor_resolves_browser_edition_as_sibling(self):
        # The expectation the recipe's wording must stay true to:
        # doctor looks for the browser edition NEXT TO the project
        # folder, not inside it. If this resolution ever changes,
        # the recipe sentence has to change with it — this pin is
        # the tripwire.
        source = (ROOT / "doctor_cli.py").read_text(encoding="utf-8")
        self.assertIn('root.parent / "browser_edition"', source)

    def _layout(self, base, *, with_sibling):
        """A minimal installation: project folder (optionally with
        the browser_edition sibling) whose START_HERE names
        serve_browser.py, as the real one does."""
        if with_sibling:
            package = base / "package"
            root = package / "xauusd_super_agent_research_v2.5.135"
            browser = package / "browser_edition"
            browser.mkdir(parents=True)
            (browser / "serve_browser.py").write_text(
                "# stub\n", encoding="utf-8")
        else:
            root = base / "xauusd_super_agent_research_v2.5.135"
        root.mkdir(parents=True)
        (root / "START_HERE_v9.9.9.md").write_text(
            "Serve the browser edition with `serve_browser.py`.\n",
            encoding="utf-8")
        return root

    def test_full_package_layout_passes_doctor_docs_check(self):
        with tempfile.TemporaryDirectory() as folder:
            root = self._layout(Path(folder), with_sibling=True)
            line = doctor_cli.check_doc_references(root)
            self.assertEqual(line["status"], "PASS")
            self.assertIn("every file the setup docs name is present",
                          line["detail"])

    def test_inner_folder_only_layout_fails_doctor_docs_check(self):
        # The pre-fix recipe's trap, reproduced: the same project
        # folder without its sibling fails the docs check, naming
        # serve_browser.py — the failure the corrected recipe
        # sentence now prevents by construction.
        with tempfile.TemporaryDirectory() as folder:
            root = self._layout(Path(folder), with_sibling=False)
            line = doctor_cli.check_doc_references(root)
            self.assertEqual(line["status"], "FAIL")
            self.assertIn("not in this installation", line["detail"])
            self.assertIn("serve_browser.py", line["detail"])


if __name__ == "__main__":
    unittest.main()
