"""v2.5.149 Bundle A — packaging strays (audit finding P1).

The shipped/public v2.5.147 slim zip contained 8 stray working-tree
files a clean build excludes: browser_edition/.ruff_cache/* (6),
.coverage (embeds local absolute paths), and a data/*.lock file.
Root cause: build_release.py's browser-edition walk excluded only
__pycache__, and the suffix exclusions covered only .pyc/.db.

These tests plant the stray class in dirty fixture trees and assert
the packaging walks never yield it — for the main walk, the browser
walk, and any walk using the shared cache exclusions — while real
files still ship.
"""
import tempfile
import unittest
from pathlib import Path

import build_release

ROOT = Path(__file__).resolve().parents[1]

STRAYS = (
    ".ruff_cache/0.17.6/1234567890",
    ".pytest_cache/v/cache/lastfailed",
    ".mypy_cache/3.12/module.json",
    "__pycache__/module.cpython-312.pyc",
    ".coverage",
    ".coverage.hostname.1234.5678",
    "data/.fib_fvg_zone_state.json.lock",
    "data/scanner.db",
    "module.pyc",
)
LEGIT = ("index.html", "app.js", "data/news_calendar.example.csv")


def _plant(base: Path) -> None:
    for rel in STRAYS + LEGIT:
        path = base / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")


def _yielded(base: Path, exclude_dirs) -> set:
    return {rel.as_posix()
            for _path, rel in build_release.iter_files(base, exclude_dirs)}


class TestPackagingStrays(unittest.TestCase):
    def test_browser_walk_excludes_strays(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            _plant(base)
            self.assertEqual(
                _yielded(base, build_release.BROWSER_EXCLUDE_DIRS),
                set(LEGIT))

    def test_main_walk_excludes_strays(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            _plant(base)
            yielded = {rel.as_posix()
                       for _p, rel in build_release.iter_files(
                           base, build_release.MAIN_EXCLUDE_DIRS,
                           build_release.MAIN_EXCLUDE_FILES)}
            self.assertEqual(yielded, set(LEGIT))

    def test_browser_and_main_share_cache_exclusions(self):
        self.assertTrue(
            build_release.CACHE_EXCLUDE_DIRS
            <= build_release.BROWSER_EXCLUDE_DIRS)
        self.assertTrue(
            build_release.CACHE_EXCLUDE_DIRS
            <= build_release.MAIN_EXCLUDE_DIRS)
        self.assertIn(".ruff_cache", build_release.BROWSER_EXCLUDE_DIRS)


class TestRefreshPins(unittest.TestCase):
    def test_pandas_and_ruff_patch_pins(self):
        req = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        dev = (ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
        self.assertIn("pandas==3.1.2", req)
        self.assertIn("ruff==0.17.7", dev)


if __name__ == "__main__":
    unittest.main()
