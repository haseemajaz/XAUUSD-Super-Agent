"""v2.5.149 Bundle C — journal filtering + honesty visibility.

- Journal panel state filter + limit: validated/capped params on the
  existing GET /api/system/cycles route (route count stays 35),
  exact-state selection in database.recent_cycles, panel chips.
  Filtering selects rows; it never upgrades a cycle's state — a
  recovered_incomplete row found through the filter is still
  recovered_incomplete, and an unknown state is an error, never a
  silently unfiltered read.
- Coverage-threshold visibility: the provisional numbers
  (300 s / 2 samples) printed where coverage counts already appear
  (digest + dashboard), with observed gap/sample extremes in the
  digest. Read-only; no threshold changes.
- Doctor webhook line: env URL validated with the delivery path's
  own _url_problem, host only, never the URL.
"""
import sqlite3
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import database as db
import digest_cli
import doctor_cli
import quote_coverage

ROOT = Path(__file__).resolve().parents[1]
TMP = str(Path.home() / "workspace" / ".tmp-v25149" / "work")


def setUpModule():
    Path(TMP).mkdir(parents=True, exist_ok=True)


def _backdate(folder, cycle_id, seconds):
    conn = sqlite3.connect(str(Path(folder) / "scanner.db"))
    stamp = datetime.fromtimestamp(time.time() - seconds,
                                   timezone.utc).isoformat()
    conn.execute("UPDATE scan_cycles SET heartbeat_utc=? WHERE cycle_id=?",
                 (stamp, cycle_id))
    conn.commit()
    conn.close()


class _DbCase(unittest.TestCase):
    def _db(self, folder):
        patchers = [patch.object(db, "DB_PATH", Path(folder) / "scanner.db"),
                    patch.object(db, "DATA_DIR", Path(folder))]
        for p in patchers:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in patchers])
        db.init_db()

    def _seed_all_states(self, folder):
        db.begin_cycle("c-committed", 3)
        db.commit_cycle("c-committed")
        db.begin_cycle("c-recovered", 1, owner="other-process")
        _backdate(folder, "c-recovered", 400)
        db.begin_cycle("c-after", 2, owner="other-process")
        _backdate(folder, "c-after", 400)
        self.assertEqual(db.recover_cycles(), 2)
        self.assertEqual(db.commit_cycle("c-after"),
                         "committed_after_recovery")
        db.begin_cycle("c-staged", 5)


class TestJournalStateFilter(_DbCase):
    def test_filter_selects_exact_state_without_upgrading(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed_all_states(folder)
            for state, cycle_id in (
                    ("committed", "c-committed"),
                    ("committed_after_recovery", "c-after"),
                    ("recovered_incomplete", "c-recovered"),
                    ("staged", "c-staged")):
                rows = db.recent_cycles(20, state=state)
                self.assertEqual([r["cycle_id"] for r in rows], [cycle_id])
                self.assertEqual(rows[0]["state"], state)

    def test_unknown_state_is_an_error_not_unfiltered(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed_all_states(folder)
            with self.assertRaises(ValueError):
                db.recent_cycles(20, state="committed-ish")
            with self.assertRaises(ValueError):
                db.recent_cycles(20, state="")

    def test_filter_respects_limit_and_order(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            for i in range(5):
                db.begin_cycle(f"c-{i}", 1)
                db.commit_cycle(f"c-{i}")
            rows = db.recent_cycles(2, state="committed")
            self.assertEqual([r["cycle_id"] for r in rows], ["c-4", "c-3"])


class TestCyclesRouteParams(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        cls.client = server.app.test_client()

    def _get(self, query):
        calls = []

        def fake(limit=20, state=None, since_utc=None, offset=0):
            calls.append((limit, state, since_utc))
            return ([{"cycle_id": "x", "state": state or "committed"}], 1, {"committed": 1, "committed_after_recovery": 0, "recovered_incomplete": 0, "staged": 0, "other": 0})

        # JSON read seam gained total/by_state in v2.5.152 C
        with patch.object(self.server, "DB_AVAILABLE", True), \
                patch.object(self.server, "recent_cycles_with_summary", fake):
            resp = self.client.get(f"/api/system/cycles{query}")
        return resp, calls

    def test_state_and_limit_params_pass_through(self):
        resp, calls = self._get("?state=recovered_incomplete&limit=50")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(calls, [(50, "recovered_incomplete", None)])
        payload = resp.get_json()
        # filter metadata gained window/since_utc in v2.5.150 Bundle C
        self.assertEqual(payload["filter"],
                         {"state": "recovered_incomplete", "limit": 50,
                          "offset": 0,
                          "window": None, "since_utc": None,
                          # v2.5.155 Bundle A (audit M1): the
                          # filter echo now carries trends.
                          "trends": False})
        self.assertEqual(payload["cycles"][0]["state"],
                         "recovered_incomplete")

    def test_defaults_unchanged(self):
        resp, calls = self._get("")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(calls, [(20, None, None)])
        self.assertEqual(resp.get_json()["filter"],
                         {"state": None, "limit": 20,
                          "offset": 0,
                          "window": None, "since_utc": None,
                          # v2.5.155 Bundle A (audit M1): the
                          # filter echo now carries trends.
                          "trends": False})

    def test_limit_is_capped(self):
        resp, calls = self._get("?limit=99999")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(calls, [(500, None, None)])

    def test_bad_params_are_400_never_unfiltered(self):
        for query in ("?state=bogus", "?state=COMMITTED", "?limit=abc",
                      "?limit=0", "?limit=-3", "?limit=1.5"):
            resp, calls = self._get(query)
            self.assertEqual(resp.status_code, 400, query)
            self.assertEqual(calls, [], query)

    def test_panel_chips_cover_every_state(self):
        html = (ROOT / "dashboard.html").read_text(encoding="utf-8")
        for state in db.JOURNAL_STATES:
            self.assertIn(f'data-journal-state="{state}"', html)
        self.assertIn('data-journal-state=""', html)
        js = (ROOT / "static" / "journal_panel.js").read_text(
            encoding="utf-8")
        self.assertIn("buildCyclesUrl", js)
        for state in db.JOURNAL_STATES:
            self.assertIn(f"'{state}'", js)


class TestCoverageVisibility(_DbCase):
    def test_thresholds_single_source_provisional(self):
        t = quote_coverage.thresholds()
        self.assertEqual(t, {"max_gap_seconds": 300.0, "min_samples": 2,
                             "provisional": True})
        self.assertEqual(t["max_gap_seconds"],
                         quote_coverage.DEFAULT_CONFIG["max_gap_seconds"])
        self.assertEqual(t["min_samples"],
                         quote_coverage.DEFAULT_CONFIG["min_samples"])

    def test_dashboard_line_numbers_match_thresholds(self):
        js = (ROOT / "static" / "dashboard_page.js").read_text(
            encoding="utf-8")
        t = quote_coverage.thresholds()
        self.assertIn(f"at least {t['min_samples']} samples", js)
        self.assertIn(f"no gap over {int(t['max_gap_seconds'])}s", js)
        self.assertIn("Provisional coverage thresholds", js)

    def test_observed_stats_extremes_and_empty(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self.assertIsNone(db.coverage_observed_stats())
            db.record_coverage(1, {"coverage_version": 1,
                                   "state": "observed-crossing",
                                   "sample_count": 40,
                                   "max_gap_seconds": 95.0})
            db.record_coverage(2, {"coverage_version": 1,
                                   "state": "insufficient-or-unknown",
                                   "sample_count": 1,
                                   "max_gap_seconds": 7200.0})
            stats = db.coverage_observed_stats()
            self.assertEqual(stats, {"records": 2,
                                     "largest_gap_seconds": 7200.0,
                                     "fewest_samples": 1})

    def test_digest_renders_thresholds_and_observed(self):
        summary = {
            "period_label": "7d", "since_utc": "2026-12-04T00:00:00+00:00",
            "generated_utc": "2026-12-11T00:00:00+00:00",
            "headline": {"state": "empty", "label": "No completed outcomes yet"},
            "message": None, "all_time": None,
            "coverage": {"observed-crossing": 3,
                         "insufficient-or-unknown": 1},
            "coverage_thresholds": quote_coverage.thresholds(),
            "coverage_observed": {"records": 4,
                                  "largest_gap_seconds": 7200.0,
                                  "fewest_samples": 1},
            "period_resolved": {"total": 0, "wins": 0, "losses": 0,
                                "total_r": 0.0, "by_grade": {}},
            "pending": 0, "cycles": {"total": 0},
        }
        html = digest_cli.render_html(summary)
        self.assertIn("Provisional thresholds", html)
        self.assertIn("at least 2 samples", html)
        self.assertIn("no gap over 300s", html)
        self.assertIn("largest in-window gap 7200s", html)
        self.assertIn("fewest samples in a window 1", html)
        self.assertIn("remain provisional", html)


class TestDoctorWebhookLine(unittest.TestCase):
    def test_unset_is_pass_off_by_default(self):
        line = doctor_cli.check_webhook({})
        self.assertEqual(line["status"], "PASS")
        self.assertIn("off by default", line["detail"])

    def test_valid_url_passes_host_only(self):
        url = "https://hooks.example.com/services/secret-token-path"
        line = doctor_cli.check_webhook(
            {"XAUUSD_ALERT_WEBHOOK_URL": url})
        self.assertEqual(line["status"], "PASS")
        self.assertIn("hooks.example.com", line["detail"])
        self.assertNotIn("secret-token-path", line["detail"])
        self.assertNotIn(url, line["detail"])
        for event in ("setup_admitted", "cycle_withheld",
                      "cycle_recovered"):
            self.assertIn(event, line["detail"])

    def test_credential_url_warns_without_leaking(self):
        url = "https://user:hunter2@hooks.example.com/secret-token"
        line = doctor_cli.check_webhook(
            {"XAUUSD_ALERT_WEBHOOK_URL": url})
        self.assertEqual(line["status"], "WARN")
        self.assertNotIn("hunter2", line["detail"])
        self.assertNotIn("secret-token", line["detail"])
        self.assertNotIn(url, line["detail"])

    def test_malformed_url_warns(self):
        line = doctor_cli.check_webhook(
            {"XAUUSD_ALERT_WEBHOOK_URL": "file:///etc/passwd"})
        self.assertEqual(line["status"], "WARN")


if __name__ == "__main__":
    unittest.main()
