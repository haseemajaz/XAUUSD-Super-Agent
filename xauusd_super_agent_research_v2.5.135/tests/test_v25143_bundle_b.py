"""v2.5.143 Bundle B — docs & digest polish (audit D1, D2, J2, D4
+ the stale-prose trio).

D1: the DOCS Task Scheduler recipe (and its cron equivalent) must
invoke the project venv's interpreter — a scheduled task has no
activated environment, so bare `python` silently never runs.
D2: the digest label keeps the requested unit — 24h is '24h',
not '1d' — while the window itself is unchanged.
J2: recent_cycles(float('inf')) must clamp like every other
out-of-range input instead of raising OverflowError.
D4: the digest carries a minimal print block.
Prose trio: current docs must not describe superseded facts
(patterns.py as a module, the smoke doc's v2.5.137 intro, the
ambiguous '(v2.5.141)' tag).
"""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import database as db
import digest_cli

ROOT = Path(__file__).resolve().parents[1]


class RecentCyclesInfinityTests(unittest.TestCase):
    def test_infinite_and_nan_limits_clamp_instead_of_raising(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(db, "DB_PATH", Path(folder) / "scanner.db"), \
                    patch.object(db, "DATA_DIR", Path(folder)):
                db.init_db()
                self.assertEqual(db.recent_cycles(float("inf")), [])
                self.assertEqual(db.recent_cycles(float("-inf")), [])
                self.assertEqual(db.recent_cycles(float("nan")), [])


class PeriodLabelTests(unittest.TestCase):
    def test_requested_unit_is_kept(self):
        self.assertEqual(digest_cli.period_label("24h"), "24h")
        self.assertEqual(digest_cli.period_label("48h"), "48h")
        self.assertEqual(digest_cli.period_label("7d"), "7d")
        self.assertEqual(digest_cli.period_label(" 24H "), "24h")

    def test_bad_period_still_a_usage_error(self):
        for bad in ("weekly", "0d", "-3h", ""):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    digest_cli.period_label(bad)

    def _collect(self, period, label=None):
        with patch.object(digest_cli.database, "get_backtest_analytics",
                          lambda: {"ready": False, "total": 0}), \
                patch.object(digest_cli.database, "get_db_stats",
                             lambda: {"pending": 0}), \
                patch.object(digest_cli.database, "setups_resolved_since",
                             lambda since: []), \
                patch.object(digest_cli.database, "cycle_summary_since",
                             lambda since: {"total": 0}):
            return digest_cli.collect(period, label)

    def test_collect_uses_the_requested_label(self):
        summary = self._collect(timedelta(hours=24),
                                digest_cli.period_label("24h"))
        self.assertEqual(summary["period_label"], "24h")
        page = digest_cli.render_html(summary)
        self.assertIn("last 24h", page)

    def test_collect_without_label_keeps_timedelta_derivation(self):
        summary = self._collect(timedelta(hours=24))
        self.assertEqual(summary["period_label"], "1d")

    def test_cli_json_reports_the_requested_label(self):
        with patch.object(digest_cli.database, "get_backtest_analytics",
                          lambda: {"ready": False, "total": 0}), \
                patch.object(digest_cli.database, "get_db_stats",
                             lambda: {"pending": 0}), \
                patch.object(digest_cli.database, "setups_resolved_since",
                             lambda since: []), \
                patch.object(digest_cli.database, "cycle_summary_since",
                             lambda since: {"total": 0}):
            out = io.StringIO()
            with redirect_stdout(out):
                code = digest_cli.main(["--period", "24h",
                                        "--stdout-json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())["period_label"],
                         "24h")


class DigestPrintTests(unittest.TestCase):
    def test_rendered_digest_has_a_print_block(self):
        with patch.object(digest_cli.database, "get_backtest_analytics",
                          lambda: {"ready": False, "total": 0}), \
                patch.object(digest_cli.database, "get_db_stats",
                             lambda: {"pending": 0}), \
                patch.object(digest_cli.database, "setups_resolved_since",
                             lambda since: []), \
                patch.object(digest_cli.database, "cycle_summary_since",
                             lambda since: {"total": 0}):
            page = digest_cli.render_html(
                digest_cli.collect(timedelta(days=7)))
        self.assertIn("@media print", page)
        self.assertIn("break-inside:avoid", page)


class DocsRecipeTests(unittest.TestCase):
    def test_scheduler_recipe_uses_the_project_venv(self):
        docs = (ROOT / "DOCS.html").read_text(encoding="utf-8")
        self.assertIn(".venv\\Scripts\\python.exe", docs)
        self.assertIn(".venv/bin/python digest_cli.py", docs)
        self.assertNotIn("program <code>python</code>", docs)
        self.assertNotIn("&amp;&amp; python digest_cli.py", docs)


class StaleProseTests(unittest.TestCase):
    def test_readme_patterns_reference_is_the_package(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("remain in `patterns.py`", readme)
        self.assertIn("remain in the `patterns/` package", readme)

    def test_smoke_doc_prose_is_current(self):
        smoke = (ROOT / "WINDOWS_MT5_SMOKE.md").read_text(
            encoding="utf-8")
        self.assertNotIn("in v2.5.137 is verified", smoke)
        self.assertNotIn("(v2.5.141):", smoke)
        self.assertIn("(check added in v2.5.141)", smoke)


if __name__ == "__main__":
    unittest.main()
