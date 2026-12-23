"""v2.5.136 Step 0 regression tests: F821 fix, pinned requirements,
baseline release manifest.

House pattern: source-level assertions where the behaviour under test
is a source property (same style as the existing substring suites).
"""
import hashlib
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestScannerFatalHandlerBinding(unittest.TestCase):
    def test_fatal_error_is_bound_to_a_regular_local(self):
        source = (ROOT / "scanner.py").read_text(encoding="utf-8")
        self.assertIn("fatal_error = e", source)

    def test_nested_mark_stopped_uses_fatal_error_not_exception_var(self):
        source = (ROOT / "scanner.py").read_text(encoding="utf-8")
        self.assertIn("self._last_fatal_error = fatal_error", source)
        self.assertIn(
            "note_sqlite_failure(fatal_error, 'stop event'", source)
        self.assertNotIn("self._last_fatal_error = e\n", source)


class TestPinnedRequirements(unittest.TestCase):
    def test_every_requirement_is_exactly_pinned(self):
        lines = [
            line.strip()
            for line in (ROOT / "requirements.txt").read_text(
                encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        self.assertTrue(lines)
        for line in lines:
            self.assertIn("==", line, line)
            self.assertNotIn(">=", line, line)

    def test_validated_versions_are_the_pins(self):
        text = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        for pin in ("flask==3.1.3", "flask-cors==6.0.5", "pandas==3.1.2",
                    "numpy==2.5.5", "scipy==1.18.1"):
            self.assertIn(pin, text)


class TestBaselineManifest(unittest.TestCase):
    def test_v25135_manifest_exists_and_verifies(self):
        # The manifest records the PRISTINE v2.5.135 baseline (git tag
        # v2.5.135). Files changed by the v2.5.136 programme itself are
        # excluded; every other present file must hash to baseline.
        changed_by_programme = {
            "ARCHIVE_POLICY.md",
            "BUILD_RELEASE.bat",
            "CHANGELOG.md",
            "DOCS.html",
            "README.md",
            "RELEASE_MANIFEST_v2.5.135.sha256",
            "SETUP_WINDOWS.bat",
            "WINDOWS_MT5_SMOKE.md",
            "alerts.py",
            "asian_studies.py",
            "backtest.html",
            "backtest.py",
            "build_info.py",
            "database.py",
            "detectors.py",
            "session_context.py",
            "build_release.py",
            "calibration.py",
            "candle_matrix.py",
            "check_lint.py",
            "dashboard.html",
            "fib_fvg_analysis.py",
            "fib_fvg_research.py",
            "gold_intelligence.py",
            "gui_dashboard.py",
            # v2.5.164 Bundle B (L2): ledger_cli.py catches
            # sqlite3.DatabaseError and prints the shared
            # recovery guidance instead of a raw traceback, so
            # it joins the changed set.
            "ledger_cli.py",
            # v2.5.167 Bundle A (L1+L2): tick_replay_cli.py
            # and fib_fvg_research_cli.py gained the
            # corrupt-input refusal catches in main(), so both
            # join the changed set (snapshot_cli.py, digest_cli.py
            # and data_snapshot.py post-date the v2.5.135 manifest
            # and are not listed in it).
            "tick_replay_cli.py",
            "fib_fvg_research_cli.py",
            # v2.5.169 Bundle A (L2): demo_report.py main()
            # gained the OSError catch around atomic_write_json,
            # so it joins the changed set (research_backtest.py
            # and backtest.py were already in it).
            "demo_report.py",
            "ma_rsi_analysis.py",
            "mt5_feed.py",
            "patterns.py",
            "playbook_strategies.py",
            "radar.html",
            "requirements.txt",
            "research_backtest.py",
            "ruff.toml",
            # v2.5.138 Bundle C (T3): the scanner's ledger gained the
            # scan-cycle journal, so trade_ledger.py joins the changed
            # set and leaves the untouched spot-check below.
            "trade_ledger.py",
            # v2.5.141 Bundle A (F3): app_paths.py gained the shared
            # startup database-recovery guidance helpers used by both
            # entry points, so it joins the changed set.
            "app_paths.py",
            # CI fix (post-v2.5.148): .gitignore's data/ exclusion
            # became data/* with example-file negations so the
            # shipped data/*.example.* files are tracked; a fresh
            # checkout previously lacked them and the docs/doctor
            # checks failed on CI.
            ".gitignore",
            # v2.5.150 Bundle B: Chart.js 4.4.1 -> 4.6.3, so the
            # notices record the new version/provenance/hash.
            "THIRD_PARTY_NOTICES.md",
            "scan_engine.py",
            "scanner.py",
            "server.py",
            "signal_filter.py",
            "smc_price_action.py",
            "trade_radar.py",
            "validate_filter.py",
            "xau_terminal.html",
        }
        manifest = ROOT / "RELEASE_MANIFEST_v2.5.135.sha256"
        self.assertTrue(manifest.exists())
        entries = {}
        for line in manifest.read_text(encoding="utf-8").splitlines():
            if line.strip():
                digest, rel = line.split("  ", 1)
                entries[rel] = digest
        self.assertGreater(len(entries), 900)
        checked = 0
        for rel, digest in entries.items():
            if rel in changed_by_programme or "/" in rel:
                continue
            target = ROOT / rel
            if not target.exists():
                continue
            actual = hashlib.sha256(target.read_bytes()).hexdigest()
            self.assertEqual(actual, digest, rel)
            checked += 1
        self.assertGreater(checked, 50)
        # Spot-check two large modules the v2.5.137 merge did not touch.
        # (database.py was in this list until the merge adopted C's
        # schema-v5 revision; it is now in changed_by_programme above.
        # detectors.py joined the changed set in Step 5a: its docstring
        # now points at the patterns package instead of patterns.py.)
        for rel in ("data_manager.py",):
            actual = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
            self.assertEqual(actual, entries[rel], rel)


if __name__ == "__main__":
    unittest.main()
