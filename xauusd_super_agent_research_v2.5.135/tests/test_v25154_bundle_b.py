"""v2.5.154 Bundle B — outcome-history filter + CSV export (audit §6 B).

- GET /api/webhook/outcomes ?event= narrows the list to one event
  from EVENT_VOCABULARY: empty, repeated or unknown is a 400, the
  same discipline as the journal ?state=. The payload echoes the
  filter as "event" (null when unfiltered) and total/count describe
  the matching records only.
- GET /api/webhook/outcomes ?format=csv renders the same filtered
  records following the journal CSV pattern exactly (outcome_csv):
  formula-injection escaping, truncation stated in X-Outcomes-*
  headers and a trailing marker row, never silent; an unreadable
  history is a 503 for the CSV form, never a file pretending to be
  complete.
- The dashboard panel gains event filter chips (persisted,
  validated) and a CSV download link mirroring the selection; the
  list validator rejects a payload whose event echo does not match
  the filter asked for, or any record of another event.
"""
import csv
import io
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import outcome_csv
import webhook_alerts
from outcome_csv import InvalidOutcomeExport

ROOT = Path(__file__).resolve().parents[1]
TMP = str(Path.home() / "workspace" / ".tmp-v25154" / "work")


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


class EventFilterTests(HistoryCase):
    def test_event_filter_narrows_list_and_echoes_filter(self):
        stamps = [datetime(2026, 12, 12, hour, 0, 0,
                           tzinfo=timezone.utc) for hour in (1, 2, 3)]
        self.write(_record(event="setup_admitted", ts=stamps[0]),
                   _record(event="cycle_withheld", outcome="failed",
                           ts=stamps[1]),
                   _record(event="cycle_recovered", ts=stamps[2]))
        payload = webhook_alerts.recent_outcomes(
            self.history, event="cycle_withheld")
        self.assertEqual(payload["event"], "cycle_withheld")
        self.assertEqual(payload["total"], 1)
        self.assertEqual(payload["count"], 1)
        self.assertEqual([r["event"] for r in payload["records"]],
                         ["cycle_withheld"])
        # Unfiltered still reports the whole tail and a null echo.
        payload = webhook_alerts.recent_outcomes(self.history)
        self.assertIsNone(payload["event"])
        self.assertEqual(payload["total"], 3)

    def test_unknown_event_is_caller_error(self):
        self.write(_record())
        with self.assertRaises(ValueError):
            webhook_alerts.recent_outcomes(self.history,
                                           event="bogus")
        with self.assertRaises(ValueError):
            webhook_alerts.recent_outcomes(self.history, event="")


class OutcomeCsvTests(unittest.TestCase):
    def test_header_fields_and_formula_escaping(self):
        rows = [_record(host="=hooks.example.com"),
                _record(event="webhook_test", error=None,
                        reason=None)]
        content = outcome_csv.outcome_csv(rows, total=2, limit=20)
        parsed = list(csv.reader(io.StringIO(content)))
        self.assertEqual(parsed[0], list(outcome_csv.FIELDS))
        # The host starting with "=" gains the spreadsheet-safety
        # apostrophe; nothing else is rewritten.
        self.assertEqual(parsed[1][3], "'=hooks.example.com")
        self.assertEqual(parsed[2][1], "webhook_test")
        self.assertEqual(parsed[2][5], "")
        self.assertEqual(len(parsed), 3)

    def test_truncation_marker_states_counts_and_limit(self):
        rows = [_record() for _ in range(2)]
        content = outcome_csv.outcome_csv(rows, total=9, limit=2)
        self.assertIn("# truncated: showing 2 of 9 matching "
                      "outcomes (limit 2)", content)
        self.assertIn("raise the limit (max 100)", content)
        self.assertNotIn("# truncated",
                         outcome_csv.outcome_csv(rows, total=2))

    def test_invalid_row_or_total_rejects_whole_export(self):
        bad = _record()
        bad["ts_utc"] = 123
        with self.assertRaises(InvalidOutcomeExport):
            outcome_csv.outcome_csv([bad])
        with self.assertRaises(InvalidOutcomeExport):
            outcome_csv.outcome_csv([_record()], total=0)
        with self.assertRaises(InvalidOutcomeExport):
            outcome_csv.outcome_csv("not-a-list")


class OutcomesRouteTests(HistoryCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        cls.client = server.app.test_client()

    def get_outcomes(self, query=""):
        with patch.object(webhook_alerts, "DATA_DIR", self.data_dir):
            return self.client.get(f"/api/webhook/outcomes{query}")

    def test_event_param_validated_and_echoed(self):
        self.write(_record(event="setup_admitted"),
                   _record(event="cycle_withheld", outcome="failed"),
                   _record(event="cycle_recovered"))
        resp = self.get_outcomes("?event=cycle_withheld")
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertEqual(payload["event"], "cycle_withheld")
        self.assertEqual(payload["total"], 1)
        self.assertEqual(payload["count"], 1)
        for bad in ("?event=bogus", "?event=",
                    "?event=cycle_withheld&event=cycle_recovered",
                    "?event=SETUP_ADMITTED"):
            resp = self.get_outcomes(bad)
            self.assertEqual(resp.status_code, 400, bad)
            self.assertIn("event", resp.get_json()["error"])
            self.assertIn("cycle_withheld",
                          resp.get_json()["allowed_events"])

    def test_event_combines_with_limit(self):
        self.write(*[_record(event="cycle_recovered")
                     for _ in range(5)],
                   _record(event="setup_admitted"))
        resp = self.get_outcomes("?event=cycle_recovered&limit=2")
        payload = resp.get_json()
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(payload["total"], 5)
        self.assertEqual(payload["count"], 2)

    def test_csv_export_headers_marker_and_event_filter(self):
        self.write(*[_record(event="cycle_recovered")
                     for _ in range(3)],
                   _record(event="setup_admitted"))
        resp = self.get_outcomes(
            "?format=csv&event=cycle_recovered&limit=2")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.mimetype, "text/csv")
        self.assertIn("attachment; filename="
                      "xauusd_webhook_outcomes_", resp.headers[
                          "Content-Disposition"])
        self.assertEqual(resp.headers["X-Outcomes-Total"], "3")
        self.assertEqual(resp.headers["X-Outcomes-Returned"], "2")
        self.assertEqual(resp.headers["X-Outcomes-Truncated"], "true")
        text = resp.data.decode("utf-8")
        # v2.5.156 Bundle B: the marker names the active event
        # filter.
        self.assertIn("# truncated: showing 2 of 3 matching "
                      "outcomes for event cycle_recovered (limit 2)",
                      text)
        # Two data rows carry the event; the v2.5.156 marker names
        # it a third time, so count the data-row shape, not the
        # bare name.
        self.assertEqual(text.count("cycle_recovered,delivered"), 2)
        self.assertNotIn("setup_admitted", text)

    def test_csv_unfiltered_and_format_validation(self):
        self.write(_record())
        resp = self.get_outcomes("?format=csv")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers["X-Outcomes-Total"], "1")
        self.assertEqual(resp.headers["X-Outcomes-Truncated"],
                         "false")
        for bad in ("?format=xml", "?format=",
                    "?format=json&format=csv"):
            resp = self.get_outcomes(bad)
            self.assertEqual(resp.status_code, 400, bad)
            self.assertIn("format", resp.get_json()["error"])

    def test_csv_unreadable_history_is_503_not_a_file(self):
        self.write(_record())
        with patch.object(webhook_alerts, "recent_outcomes",
                          return_value={
                              "available": False, "records": [],
                              "total": 0}):
            resp = self.get_outcomes("?format=csv")
        self.assertEqual(resp.status_code, 503)
        self.assertIn("could not be read",
                      resp.get_json()["error"])

    def test_routes_still_36(self):
        rules = [r for r in self.server.app.url_map.iter_rules()
                 if r.endpoint != "static"]
        self.assertEqual(len(rules), 36)


class PanelTests(unittest.TestCase):
    def test_panel_event_chips_and_csv_link(self):
        html = (ROOT / "dashboard.html").read_text(encoding="utf-8")
        for event in ("setup_admitted", "cycle_withheld",
                      "cycle_recovered", "webhook_test", "webhook"):
            self.assertIn(f'data-outcome-event="{event}"', html)
        self.assertIn('id="webhook-outcomes-download"', html)
        js = (ROOT / "static" / "webhook_status.js").read_text(
            encoding="utf-8")
        self.assertIn("buildOutcomesUrl", js)
        self.assertIn("buildOutcomesCsvUrl", js)
        self.assertIn("storedOutcomeEvent", js)
        self.assertIn("OUTCOME_EVENT_STORAGE_KEY", js)
        self.assertNotIn("innerHTML", js)


if __name__ == "__main__":
    unittest.main()
