"""v2.5.150 Bundle A — hardening fixes (audit M1, L1–L5).

M1/L5 packaging-guard completeness lives in the extended dirty-tree
fixture in test_v25149_bundle_a.py. This file pins the rest:
L1 empty/repeated journal params are 400, L2 panel race guard +
filter persistence, L3 coverage display independence, L4 webhook
port/host validation + doctor precedence caveat on every line.
"""
import unittest
from pathlib import Path
from unittest.mock import patch

import digest_cli
import doctor_cli
import quote_coverage
import webhook_alerts

ROOT = Path(__file__).resolve().parents[1]


class TestCyclesRouteStrictParams(unittest.TestCase):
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

    def test_empty_state_is_400_never_unfiltered(self):
        resp, calls = self._get("?state=")
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(calls, [])
        payload = resp.get_json()
        self.assertIn("error", payload)
        self.assertIn("committed", payload["allowed_states"])

    def test_repeated_state_is_400_either_order(self):
        for query in ("?state=committed&state=bogus",
                      "?state=bogus&state=committed",
                      "?state=committed&state=committed"):
            resp, calls = self._get(query)
            self.assertEqual(resp.status_code, 400, query)
            self.assertEqual(calls, [], query)

    def test_repeated_limit_is_400(self):
        resp, calls = self._get("?limit=5&limit=2")
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(calls, [])

    def test_limit_requires_strict_ascii_digits(self):
        for query in ("?limit=5_0", "?limit=%D9%A5", "?limit=+5",
                      "?limit=%205%20", "?limit=", "?limit=-3"):
            resp, calls = self._get(query)
            self.assertEqual(resp.status_code, 400, query)
            self.assertEqual(calls, [], query)

    def test_limit_leading_zeros_and_huge_still_work(self):
        resp, calls = self._get("?limit=005")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(calls, [(5, None, None)])
        resp, calls = self._get("?limit=" + "9" * 5000)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(calls, [(500, None, None)])
        resp, calls = self._get("?limit=" + "0" * 5000)
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(calls, [])


class TestPanelRaceGuardAndPersistence(unittest.TestCase):
    def test_panel_wires_guard_and_persistence(self):
        js = (ROOT / "static" / "journal_panel.js").read_text(
            encoding="utf-8")
        self.assertIn("createRefreshGuard", js)
        self.assertIn("guard.isCurrent(token)", js)
        self.assertIn("localStorage.getItem(FILTER_STORAGE_KEY)", js)
        # Bundle C shares chip wiring; persistence is via storageKey.
        self.assertIn("localStorage.setItem(storageKey,get())", js)
        self.assertIn("FILTER_STORAGE_KEY,()=>filterState", js)
        self.assertIn("storedFilterState", js)


def _summary(coverage, observed):
    return {
        "period_label": "7d", "since_utc": "2026-12-04T00:00:00+00:00",
        "generated_utc": "2026-12-11T00:00:00+00:00",
        "headline": {"state": "empty",
                     "label": "No completed outcomes yet"},
        "message": None, "all_time": None,
        "coverage": coverage,
        "coverage_thresholds": quote_coverage.thresholds(),
        "coverage_observed": observed,
        "period_resolved": {"total": 0, "wins": 0, "losses": 0,
                            "total_r": 0.0, "by_grade": {}},
        "pending": 0, "cycles": {"total": 0},
    }


class TestCoverageDisplayIndependence(unittest.TestCase):
    OBSERVED = {"records": 4, "largest_gap_seconds": 7200.0,
                "fewest_samples": 1}

    def test_digest_none_counts_keep_thresholds_and_observed(self):
        html = digest_cli.render_html(_summary(None, self.OBSERVED))
        self.assertIn("Coverage counts unavailable", html)
        self.assertIn("Provisional thresholds", html)
        self.assertIn("at least 2 samples", html)
        self.assertIn("largest in-window gap 7200s", html)
        self.assertIn("fewest samples in a window 1", html)

    def test_digest_empty_counts_and_no_observed(self):
        html = digest_cli.render_html(_summary({}, None))
        self.assertIn("Coverage counts unavailable", html)
        self.assertIn("Provisional thresholds", html)
        self.assertIn("No coverage records stored yet", html)

    def test_digest_counts_still_render(self):
        html = digest_cli.render_html(
            _summary({"observed-crossing": 3}, None))
        self.assertIn("observed-crossing: 3", html)
        self.assertNotIn("Coverage counts unavailable", html)

    def test_dashboard_thresholds_not_gated_on_coverage(self):
        js = (ROOT / "static" / "dashboard_page.js").read_text(
            encoding="utf-8")
        self.assertIn("Coverage counts unavailable.", js)
        self.assertNotIn("if(d.coverage)text+=' Coverage:", js)
        # The thresholds sentence is appended unconditionally.
        self.assertIn(
            "text+=' Provisional coverage thresholds:", js)


class TestWebhookPortHostValidation(unittest.TestCase):
    def test_bad_port_and_host_rejected(self):
        for url in ("https://hooks.example.com:abc/hook",
                    "https://hooks.example.com:99999/hook",
                    "https://hooks.example.com:0/hook",
                    "https://exa mple.com/hook",
                    "https://hooks_example.com/hook",
                    "https://-hooks.example.com/hook",
                    "https://hooks..example.com/hook"):
            self.assertIsNotNone(webhook_alerts._url_problem(url), url)

    def test_valid_hosts_still_pass(self):
        for url in ("https://hooks.example.com/services/token",
                    "https://hooks.example.com:8443/hook",
                    "http://127.0.0.1:9/hook",
                    "http://[::1]:5000/hook",
                    "http://localhost:5000/hook",
                    "http://cfg/hook",
                    "https://hooks.example.com./hook",
                    "https://discord.com/api/webhooks/1/token"):
            self.assertIsNone(webhook_alerts._url_problem(url), url)

    def test_problem_text_never_echoes_url_parts(self):
        for url in ("https://hooks.example.com:abc/SECRETTOKEN",
                    "https://user:hunter2@hooks_example.com/SECRET",
                    "https://hooks.example.com/hook?key=SECRET#SECRET"):
            problem = webhook_alerts._url_problem(url)
            if problem is not None:
                self.assertNotIn("SECRET", problem)
                self.assertNotIn("hunter2", problem)

    def test_delivery_path_agrees_with_doctor(self):
        # configured_url (load path) resolves undeliverable to off.
        with patch.dict("os.environ",
                        {"XAUUSD_ALERT_WEBHOOK_URL":
                         "https://hooks.example.com:99999/hook"}):
            self.assertEqual(webhook_alerts.configured_url(), "")


class TestDoctorWebhookCaveatAndLeaks(unittest.TestCase):
    def test_precedence_caveat_on_all_lines(self):
        cases = ({},
                 {"XAUUSD_ALERT_WEBHOOK_URL":
                  "https://hooks.example.com/hook"},
                 {"XAUUSD_ALERT_WEBHOOK_URL":
                  "https://hooks.example.com:abc/hook"})
        for env in cases:
            line = doctor_cli.check_webhook(env)
            self.assertIn("--webhook-url", line["detail"], env)

    def test_bad_port_host_warn_not_pass(self):
        for url in ("https://hooks.example.com:abc/hook",
                    "https://hooks.example.com:99999/hook",
                    "https://exa mple.com/hook",
                    "https://hooks_example.com/hook"):
            line = doctor_cli.check_webhook(
                {"XAUUSD_ALERT_WEBHOOK_URL": url})
            self.assertEqual(line["status"], "WARN", url)

    def test_no_secret_leakage_any_shape(self):
        secret = "SECRETTOKEN123"
        for url in (f"https://hooks.example.com/{secret}",
                    f"https://user:{secret}@hooks.example.com/hook",
                    f"https://hooks.example.com/hook?key={secret}",
                    f"https://hooks.example.com/hook#{secret}",
                    f"https://hooks.example.com:abc/{secret}"):
            line = doctor_cli.check_webhook(
                {"XAUUSD_ALERT_WEBHOOK_URL": url})
            self.assertNotIn(secret, line["detail"], url)
            self.assertNotIn(url, line["detail"], url)


if __name__ == "__main__":
    unittest.main()
