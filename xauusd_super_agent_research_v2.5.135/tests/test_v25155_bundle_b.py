"""v2.5.155 Bundle B — outcome-history window filter + show-more
(audit §6 B).

- GET /api/webhook/outcomes ?window= narrows the list to one of
  24h/7d/30d (the journal's window discipline: a look-back from
  the reader's clock, inclusive below and at now above, so a
  record exactly at the bound is in and a future-dated record
  belongs to no past window). Empty, repeated or unknown is a
  400, the same discipline as ?event=. Window and event combine,
  limit applies after both filters, and the payload echoes the
  window as "window" plus the exact bound as "since_utc" (both
  null when unwindowed); total/count describe the windowed
  matching records in the bounded tail read only, with truncated
  still disclosing the cap. The CSV form takes the same window,
  so its headers and truncation marker describe the same
  windowed matching set.
- The dashboard panel gains time-window chips (persisted,
  validated, like the event chips) and a "show more" button that
  fetches limit=100 instead of 20 on demand — bounded at the
  route's 100-row cap, no pagination past it — and the CSV
  download link mirrors the window and event selection.
"""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import webhook_alerts

ROOT = Path(__file__).resolve().parents[1]
TMP = str(Path.home() / "workspace" / ".tmp-v25155" / "b" / "work")


def setUpModule():
    Path(TMP).mkdir(parents=True, exist_ok=True)


def _record(event="cycle_recovered", outcome="delivered",
            host="hooks.example.com", process="web", error=None,
            reason=None, ts=None):
    return {"ts_utc": (ts or datetime.now(timezone.utc)).isoformat(),
            "event": event, "outcome": outcome, "host": host,
            "process": process, "error": error, "reason": reason}


class HistoryCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=TMP)
        self.addCleanup(self._tmp.cleanup)
        self.data_dir = Path(self._tmp.name)
        self.history = self.data_dir / webhook_alerts.HISTORY_FILENAME
        webhook_alerts._outcome_cache.clear()
        self.addCleanup(webhook_alerts._outcome_cache.clear)

    def write(self, *records, extra=""):
        self.history.write_text(
            "".join(json.dumps(r, sort_keys=True) + "\n"
                    for r in records) + extra,
            encoding="utf-8")


class WindowFilterTests(HistoryCase):
    NOW = datetime(2026, 12, 14, 12, 0, 0, tzinfo=timezone.utc)

    def test_window_bounds_are_inclusive_below_and_at_now(self):
        # 24h window: since is exactly 2026-12-13 12:00 UTC.
        self.write(_record(ts=self.NOW - timedelta(hours=24)),
                   _record(ts=self.NOW - timedelta(hours=24,
                                                   seconds=1)),
                   _record(ts=self.NOW),
                   _record(ts=self.NOW + timedelta(hours=1)),
                   _record(ts=self.NOW - timedelta(days=40)))
        payload = webhook_alerts.recent_outcomes(
            self.history, window="24h", now=self.NOW)
        self.assertEqual(payload["window"], "24h")
        self.assertEqual(payload["since_utc"],
                         (self.NOW - timedelta(hours=24)).isoformat())
        self.assertEqual(payload["total"], 2)
        self.assertEqual(
            [r["ts_utc"] for r in payload["records"]],
            [self.NOW.isoformat(),
             (self.NOW - timedelta(hours=24)).isoformat()])
        # The 30d window takes the 24h pair plus the 24h+1s row;
        # the 40d row and the future-dated row stay out of both.
        payload = webhook_alerts.recent_outcomes(
            self.history, window="30d", now=self.NOW)
        self.assertEqual(payload["total"], 3)
        # Unwindowed still shows every valid record, including
        # the future-dated one — no history silently dropped.
        payload = webhook_alerts.recent_outcomes(
            self.history, now=self.NOW)
        self.assertIsNone(payload["window"])
        self.assertIsNone(payload["since_utc"])
        self.assertEqual(payload["total"], 5)

    def test_window_combines_with_event(self):
        self.write(_record(event="cycle_recovered",
                           ts=self.NOW - timedelta(hours=1)),
                   _record(event="setup_admitted",
                           ts=self.NOW - timedelta(hours=2)),
                   _record(event="cycle_recovered",
                           ts=self.NOW - timedelta(days=10)))
        payload = webhook_alerts.recent_outcomes(
            self.history, window="7d", event="cycle_recovered",
            now=self.NOW)
        self.assertEqual(payload["total"], 1)
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["event"], "cycle_recovered")
        self.assertEqual(payload["window"], "7d")
        self.assertEqual([r["event"] for r in payload["records"]],
                         ["cycle_recovered"])
        # The same event unwindowed sees both recovered rows.
        payload = webhook_alerts.recent_outcomes(
            self.history, event="cycle_recovered", now=self.NOW)
        self.assertEqual(payload["total"], 2)

    def test_unknown_or_empty_window_is_caller_error(self):
        self.write(_record())
        for bad in ("bogus", "", "24H", "1d"):
            with self.assertRaises(ValueError, msg=bad):
                webhook_alerts.recent_outcomes(self.history,
                                               window=bad)

    def test_windowed_total_is_tail_scoped_like_before(self):
        # Limit applies after the window filter, and total counts
        # the windowed matching set, not the whole tail.
        self.write(*[_record(ts=self.NOW - timedelta(hours=i))
                     for i in range(5)],
                   *[_record(ts=self.NOW - timedelta(days=10 + i))
                     for i in range(3)])
        payload = webhook_alerts.recent_outcomes(
            self.history, window="24h", limit=2, now=self.NOW)
        self.assertEqual(payload["total"], 5)
        self.assertEqual(payload["count"], 2)
        self.assertEqual(payload["limit"], 2)


class OutcomesWindowRouteTests(HistoryCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        cls.client = server.app.test_client()

    def get_outcomes(self, query=""):
        with patch.object(webhook_alerts, "DATA_DIR", self.data_dir):
            return self.client.get(f"/api/webhook/outcomes{query}")

    def _seed_relative(self):
        now = datetime.now(timezone.utc)
        self.write(_record(ts=now - timedelta(hours=1)),
                   _record(event="setup_admitted",
                           ts=now - timedelta(hours=25)),
                   _record(ts=now - timedelta(days=8)),
                   _record(ts=now - timedelta(days=31)))

    def test_window_param_validated_and_echoed(self):
        self._seed_relative()
        resp = self.get_outcomes("?window=24h")
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertEqual(payload["window"], "24h")
        self.assertEqual(payload["total"], 1)
        self.assertEqual(payload["count"], 1)
        self.assertIsNotNone(payload["since_utc"])
        # 7d takes the 25h row too; 30d takes the 8d row; the
        # 31d row is outside every served window.
        self.assertEqual(self.get_outcomes(
            "?window=7d").get_json()["total"], 2)
        self.assertEqual(self.get_outcomes(
            "?window=30d").get_json()["total"], 3)
        self.assertIsNone(self.get_outcomes().get_json()["window"])
        for bad in ("?window=bogus", "?window=",
                    "?window=24h&window=7d", "?window=24H"):
            resp = self.get_outcomes(bad)
            self.assertEqual(resp.status_code, 400, bad)
            self.assertIn("window", resp.get_json()["error"])
            self.assertIn("24h", resp.get_json()["allowed_windows"])

    def test_window_combines_with_event_and_limit(self):
        now = datetime.now(timezone.utc)
        self.write(_record(event="cycle_recovered",
                           ts=now - timedelta(hours=1)),
                   _record(event="cycle_recovered",
                           ts=now - timedelta(hours=2)),
                   _record(event="setup_admitted",
                           ts=now - timedelta(hours=3)),
                   _record(event="cycle_recovered",
                           ts=now - timedelta(days=10)))
        resp = self.get_outcomes(
            "?window=24h&event=cycle_recovered&limit=1")
        payload = resp.get_json()
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(payload["window"], "24h")
        self.assertEqual(payload["event"], "cycle_recovered")
        self.assertEqual(payload["total"], 2)
        self.assertEqual(payload["count"], 1)

    def test_csv_under_window_headers_marker_and_truncation(self):
        now = datetime.now(timezone.utc)
        self.write(*[_record(ts=now - timedelta(hours=i))
                     for i in range(5)],
                   *[_record(ts=now - timedelta(days=10 + i))
                     for i in range(3)])
        resp = self.get_outcomes("?format=csv&window=24h&limit=2")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.mimetype, "text/csv")
        # Headers and marker describe the windowed matching set
        # (5 in the window), not the whole tail (8).
        self.assertEqual(resp.headers["X-Outcomes-Total"], "5")
        self.assertEqual(resp.headers["X-Outcomes-Returned"], "2")
        self.assertEqual(resp.headers["X-Outcomes-Truncated"],
                         "true")
        text = resp.data.decode("utf-8")
        # v2.5.156 Bundle B: the marker names the active window
        # filter.
        self.assertIn("# truncated: showing 2 of 5 matching "
                      "outcomes in the last 24 hours (limit 2)", text)
        # Untruncated windowed export carries no marker.
        resp = self.get_outcomes("?format=csv&window=7d&limit=100")
        self.assertEqual(resp.headers["X-Outcomes-Total"], "5")
        self.assertEqual(resp.headers["X-Outcomes-Truncated"],
                         "false")
        self.assertNotIn("# truncated",
                         resp.data.decode("utf-8"))

    def test_csv_window_combines_with_event(self):
        now = datetime.now(timezone.utc)
        self.write(_record(event="cycle_recovered",
                           ts=now - timedelta(hours=1)),
                   _record(event="setup_admitted",
                           ts=now - timedelta(hours=2)),
                   _record(event="cycle_recovered",
                           ts=now - timedelta(days=10)))
        resp = self.get_outcomes(
            "?format=csv&window=24h&event=cycle_recovered")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers["X-Outcomes-Total"], "1")
        text = resp.data.decode("utf-8")
        self.assertEqual(text.count("cycle_recovered"), 1)
        self.assertNotIn("setup_admitted", text)

    def test_routes_still_36(self):
        rules = [r for r in self.server.app.url_map.iter_rules()
                 if r.endpoint != "static"]
        self.assertEqual(len(rules), 36)


class PanelTests(unittest.TestCase):
    def test_panel_window_chips_show_more_and_csv_link(self):
        html = (ROOT / "dashboard.html").read_text(encoding="utf-8")
        for window in ("", "24h", "7d", "30d"):
            self.assertIn(f'data-outcome-window="{window}"', html)
        self.assertIn('id="webhook-outcomes-show-more"', html)
        self.assertIn('id="webhook-outcomes-download"', html)
        self.assertIn("event and time-window filters", html)
        js = (ROOT / "static" / "webhook_status.js").read_text(
            encoding="utf-8")
        for name in ("storedOutcomeWindow", "windowLabel",
                     "moreOutcomesAvailable", "OUTCOME_WINDOW_STORAGE_KEY",
                     "OUTCOME_FILTER_WINDOWS"):
            self.assertIn(name, js)
        self.assertIn("summariseRecentOutcomes(recent,requestedEvent,requestedWindow)", js)
        # v2.5.160 Bundle A: the refresh now also passes the
        # pinned window bound on later pages.
        self.assertIn("buildOutcomesUrl(requestedEvent,expanded?100:20,requestedWindow,expanded?outcomesOffset:0,expanded&&outcomesOffset>0?pinnedSinceUtc:null)", js)
        # v2.5.161 Bundle A: the download link now also carries
        # the active pin, so the file covers the same pinned
        # window as the rows on screen.
        self.assertIn("buildOutcomesCsvUrl(filterEvent,filterWindow,pinnedSinceUtc)", js)
        self.assertNotIn("innerHTML", js)


if __name__ == "__main__":
    unittest.main()
