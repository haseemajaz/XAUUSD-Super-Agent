"""v2.5.152 Bundle C — journal insights + doctor journal check.

Audit sections 5b/5c, 6: the cycles JSON gains total + by-state
summary and the panel renders them; the doctor gains a journal
check (16 -> 17 checks) over both stores.

Pinned semantics: ``total`` matches BOTH filters (state and
window), like the CSV total; ``summary.by_state`` respects the
window only and ignores the state filter, labelled by
``summary.by_state_scope`` ("window" / "all_time"), so a state
chip never collapses the breakdown to one state. All-time
by_state includes the future-dated/unparseable rows the
unwindowed list shows; windowed by_state excludes them with the
same parse-correct [since, now] membership as the rows. States
are counted as stored, never upgraded; a state outside the
vocabulary counts under "other", never echoed. The doctor line
surfaces the future/unparseable start stamps Bundle A's windows
exclude, read-only, in both databases.
"""
import hashlib
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import database as db
import digest_cli
import doctor_cli

ROOT = Path(__file__).resolve().parents[1]
TMP = str(Path.home() / "workspace" / ".tmp-v25152" / "work")
NOW = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)


def setUpModule():
    Path(TMP).mkdir(parents=True, exist_ok=True)


def _stamp(moment):
    return moment.astimezone(timezone.utc).isoformat()


class _DbCase(unittest.TestCase):
    def _db(self, folder):
        patchers = [patch.object(db, "DB_PATH",
                                 Path(folder) / "scanner.db"),
                    patch.object(db, "DATA_DIR", Path(folder))]
        for patcher in patchers:
            patcher.start()
        self.addCleanup(lambda: [p.stop() for p in patchers])
        db.init_db()

    def _seed(self, folder, rows, filename="scanner.db"):
        conn = sqlite3.connect(str(Path(folder) / filename))
        conn.execute(
            "CREATE TABLE IF NOT EXISTS scan_cycles ("
            "cycle_id TEXT PRIMARY KEY, state TEXT NOT NULL "
            "DEFAULT 'staged', scan_count INTEGER NOT NULL "
            "DEFAULT 0, started_utc TEXT NOT NULL DEFAULT '', "
            "committed_utc TEXT NOT NULL DEFAULT '', owner TEXT "
            "NOT NULL DEFAULT '', heartbeat_utc TEXT NOT NULL "
            "DEFAULT '')")
        for cycle_id, state, started in rows:
            conn.execute(
                "INSERT INTO scan_cycles(cycle_id,state,scan_count,"
                "started_utc,owner,heartbeat_utc) "
                "VALUES (?,?,1,?,?,?)",
                (cycle_id, state, started, "test", started))
        conn.commit()
        conn.close()


class SummarySemanticsTests(_DbCase):
    def _seed_mix(self, folder):
        now = datetime.now(timezone.utc)
        self._seed(folder, [
            ("c1", "committed", _stamp(now - timedelta(hours=1))),
            ("c2", "committed", _stamp(now - timedelta(hours=2))),
            ("c3", "recovered_incomplete",
             _stamp(now - timedelta(hours=3))),
            ("c4", "staged", _stamp(now - timedelta(minutes=5))),
            ("c-old", "committed", _stamp(now - timedelta(days=40))),
            ("c-future", "staged", _stamp(now + timedelta(days=1))),
            ("c-garbage", "committed", "zzz"),
            ("c-unknown", "planted-state",
             _stamp(now - timedelta(hours=1))),
        ])
        return now

    def test_all_time_total_filtered_by_state_unfiltered(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed_mix(folder)
            rows, total, by_state = db.recent_cycles_with_summary(2)
            self.assertEqual(len(rows), 2)  # limit caps rows only
            self.assertEqual(total, 8)
            # All-time by_state includes future + garbage rows,
            # exactly like the unwindowed list; unknown -> other.
            self.assertEqual(by_state, {
                "committed": 4, "committed_after_recovery": 0,
                "recovered_incomplete": 1, "staged": 2, "other": 1})
            self.assertEqual(sum(by_state.values()), 8)
            # State filter narrows total, never the breakdown.
            rows, total, by_state = db.recent_cycles_with_summary(
                500, state="staged")
            self.assertEqual(total, 2)
            self.assertEqual({r["state"] for r in rows}, {"staged"})
            self.assertEqual(by_state["committed"], 4)
            self.assertEqual(sum(by_state.values()), 8)

    def test_windowed_total_both_filters_by_state_window_only(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            now = self._seed_mix(folder)
            since = _stamp(now - timedelta(days=7))
            rows, total, by_state = db.recent_cycles_with_summary(
                1, state="committed", since_utc=since)
            # committed in window: c1, c2 (old/future/garbage out).
            self.assertEqual(total, 2)
            self.assertEqual(len(rows), 1)
            # by_state: every state in the window, state filter
            # ignored; future/garbage/old excluded from both.
            self.assertEqual(by_state, {
                "committed": 2, "committed_after_recovery": 0,
                "recovered_incomplete": 1, "staged": 1, "other": 1})
            self.assertEqual(sum(by_state.values()), 5)

    def test_empty_journal_zero_filled_and_validation(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            rows, total, by_state = db.recent_cycles_with_summary()
            self.assertEqual((rows, total), ([], 0))
            self.assertEqual(by_state, {
                "committed": 0, "committed_after_recovery": 0,
                "recovered_incomplete": 0, "staged": 0, "other": 0})
            with self.assertRaises(ValueError):
                db.recent_cycles_with_summary(state="bogus")
            with self.assertRaises(ValueError):
                db.recent_cycles_with_summary(since_utc="junk")

    def test_with_total_parity_unchanged_for_csv(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            now = self._seed_mix(folder)
            since = _stamp(now - timedelta(days=7))
            for kwargs in ({}, {"state": "staged"},
                           {"since_utc": since},
                           {"state": "committed",
                            "since_utc": since}):
                rows, total = db.recent_cycles_with_total(
                    3, **kwargs)
                rows2, total2, _ = db.recent_cycles_with_summary(
                    3, **kwargs)
                self.assertEqual(total, total2, kwargs)
                self.assertEqual([r["cycle_id"] for r in rows],
                                 [r["cycle_id"] for r in rows2],
                                 kwargs)


class CyclesRouteSummaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        cls.client = server.app.test_client()

    def _get(self, query):
        calls = []

        def fake(limit=20, state=None, since_utc=None, offset=0):
            calls.append((limit, state, since_utc))
            by_state = {"committed": 4,
                        "committed_after_recovery": 1,
                        "recovered_incomplete": 2, "staged": 1,
                        "other": 0}
            return ([{"cycle_id": "x",
                      "state": state or "committed"}], 3, by_state)

        with patch.object(self.server, "DB_AVAILABLE", True), \
                patch.object(self.server,
                             "recent_cycles_with_summary", fake), \
                patch.object(self.server, "journal_trends",
                             lambda: {"windows": {}, "streaks":
                                      {"ready": 0, "withheld": 0},
                                      "excluded": 0}):
            # v2.5.155 Bundle A (audit M1): trends is computed
            # only when asked — the plain call carries no trends
            # any more, so the trends assertion asks for it, and
            # the cache is reset so no earlier fake payload can
            # leak into this request.
            self.server._reset_trends_cache()
            resp = self.client.get(f"/api/system/cycles{query}")
        return resp, calls

    def test_payload_total_summary_scope_routes_now_36(self):
        rules = [r for r in self.server.app.url_map.iter_rules()
                 if r.endpoint != "static"]
        self.assertEqual(len(rules), 36)
        resp, _calls = self._get("?trends=1")
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["total"], 3)
        self.assertEqual(payload["summary"]["by_state_scope"],
                         "all_time")
        self.assertEqual(payload["summary"]["by_state_total"], 8)
        self.assertEqual(payload["summary"]["by_state"]["staged"], 1)
        # v2.5.153 Bundle C: the trends seam is patched alongside
        # the summary seam, and the payload carries it.
        self.assertEqual(payload["summary"]["trends"]["streaks"],
                         {"ready": 0, "withheld": 0})

    def test_window_scope_labelled_and_filters_pass_through(self):
        resp, calls = self._get("?state=staged&window=7d&limit=5")
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertEqual(payload["summary"]["by_state_scope"],
                         "window")
        self.assertEqual(payload["filter"]["state"], "staged")
        self.assertEqual(payload["filter"]["window"], "7d")
        self.assertEqual(calls[0][:2], (5, "staged"))
        self.assertEqual(calls[0][2],
                         payload["filter"]["since_utc"])


class DoctorJournalTests(_DbCase):
    def test_missing_databases_pass_and_create_nothing(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            line = doctor_cli.check_journal(folder, now=NOW)
            self.assertEqual(line["status"], doctor_cli.PASS)
            self.assertEqual(line["check"], "journal")
            self.assertIn("no scanner.db yet", line["detail"])
            self.assertIn("no super_agent.db yet", line["detail"])
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_run_checks_is_18_with_journal_trends_line(self):
        # v2.5.155 Bundle C: the doctor gains a journal-trends
        # line (17 -> 18 checks).
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            lines = doctor_cli.run_checks(data_dir=folder, port=0)
            self.assertEqual(len(lines), 18)
            self.assertIn("journal",
                          [entry["check"] for entry in lines])
            self.assertIn("journal-trends",
                          [entry["check"] for entry in lines])

    def test_counts_oldest_staged_and_stamp_anomalies_warn(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seed(folder, [
                ("c1", "committed", _stamp(NOW - timedelta(days=2))),
                ("c2", "staged", _stamp(NOW - timedelta(hours=3))),
                ("c3", "staged",
                 _stamp(NOW - timedelta(minutes=30))),
                ("c4", "recovered_incomplete",
                 _stamp(NOW + timedelta(days=1))),
                ("c5", "committed", "zzz"),
                ("c6", "planted-secret-state",
                 _stamp(NOW - timedelta(hours=1))),
            ])
            self._seed(folder, [
                ("l1", "committed_after_recovery",
                 _stamp(NOW - timedelta(hours=1))),
            ], filename="super_agent.db")
            before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                      for p in Path(folder).iterdir()}
            line = doctor_cli.check_journal(folder, now=NOW)
            self.assertEqual(line["status"], doctor_cli.WARN)
            detail = line["detail"]
            self.assertIn("research journal: 6 cycles", detail)
            self.assertIn("2 committed", detail)
            self.assertIn("1 recovered incomplete, 2 staged", detail)
            self.assertIn("1 in an unrecognised state", detail)
            self.assertIn("oldest staged cycle started 3h ago",
                          detail)
            self.assertIn("1 future-dated and 1 unparseable",
                          detail)
            self.assertIn("ledger journal: 1 cycles", detail)
            self.assertIn("1 committed after recovery", detail)
            self.assertIn("no staged cycles", detail)
            # Stored state strings are counted, never echoed; the
            # read leaves both files byte-identical, no sidecars.
            self.assertNotIn("planted-secret-state", detail)
            after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                     for p in Path(folder).iterdir()}
            self.assertEqual(before, after)

    def test_clean_journal_passes(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seed(folder, [
                ("c1", "committed", _stamp(NOW - timedelta(hours=1))),
                ("c2", "staged", _stamp(NOW - timedelta(minutes=2))),
            ])
            line = doctor_cli.check_journal(folder, now=NOW)
            self.assertEqual(line["status"], doctor_cli.PASS)
            self.assertIn("oldest staged cycle started 2m ago",
                          line["detail"])
            self.assertNotIn("future-dated", line["detail"])

    def test_future_and_unparseable_staged_age_wording(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seed(folder, [
                ("c1", "staged", _stamp(NOW + timedelta(days=2))),
            ])
            line = doctor_cli.check_journal(folder, now=NOW)
            self.assertEqual(line["status"], doctor_cli.WARN)
            self.assertIn("oldest staged cycle is future-dated "
                          "(2d ahead", line["detail"])
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._seed(folder, [("c1", "staged", "not-a-stamp")])
            line = doctor_cli.check_journal(folder, now=NOW)
            self.assertEqual(line["status"], doctor_cli.WARN)
            self.assertIn("oldest staged age unavailable",
                          line["detail"])
            self.assertIn("0 future-dated and 1 unparseable",
                          line["detail"])

    def test_corrupt_and_directory_warn_never_crash_or_create(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            (Path(folder) / "scanner.db").write_bytes(
                b"not a database at all" * 10)
            line = doctor_cli.check_journal(folder, now=NOW)
            self.assertEqual(line["status"], doctor_cli.WARN)
            self.assertIn("research journal unavailable",
                          line["detail"])
            self.assertEqual(
                sorted(p.name for p in Path(folder).iterdir()),
                ["scanner.db"])
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            (Path(folder) / "scanner.db").mkdir()
            line = doctor_cli.check_journal(folder, now=NOW)
            self.assertEqual(line["status"], doctor_cli.WARN)
            self.assertIn("is a directory", line["detail"])

    def test_quoted_path_with_hash_percent_and_space(self):
        # Bundle A URI-quoting lesson: the journal read must open
        # the real file in a path holding #, % and spaces.
        with tempfile.TemporaryDirectory(dir=TMP) as base:
            folder = Path(base) / "data #1 %20 dir"
            folder.mkdir()
            self._seed(folder, [
                ("c1", "committed", _stamp(NOW - timedelta(hours=1))),
            ])
            line = doctor_cli.check_journal(folder, now=NOW)
            self.assertEqual(line["status"], doctor_cli.PASS)
            self.assertIn("research journal: 1 cycles",
                          line["detail"])
            self.assertEqual(
                sorted(p.name for p in folder.iterdir()),
                ["scanner.db"])


class DigestParityTests(unittest.TestCase):
    def _render(self, cycles):
        summary = {
            "headline": {"state": "empty", "label": "Empty"},
            "period_label": "7d", "since_utc": "2026-12-05",
            "generated_utc": "2026-12-12T00:00:00+00:00",
            "message": None, "all_time": None, "coverage": None,
            "coverage_thresholds": {"min_samples": 2,
                                    "max_gap_seconds": 300},
            "coverage_observed": None,
            "period_resolved": {"total": 0, "wins": 0, "losses": 0,
                                "total_r": 0.0, "by_grade": {}},
            "pending": 0, "cycles": cycles,
            "webhook_history": None,
        }
        return digest_cli.render_html(summary)

    def test_unknown_state_remainder_stated_never_echoed(self):
        rendered = self._render({
            "total": 5, "committed": 3, "staged": 1,
            "planted-secret-state": 1})
        self.assertIn("5 cycles started: 3 committed", rendered)
        self.assertIn("1 in an unrecognised state", rendered)
        self.assertNotIn("planted-secret-state", rendered)

    def test_named_states_sum_to_total_no_remainder(self):
        rendered = self._render({
            "total": 4, "committed": 3, "staged": 1})
        self.assertIn("4 cycles started", rendered)
        self.assertNotIn("unrecognised state", rendered)


class PanelAndDocsTests(unittest.TestCase):
    def test_panel_summary_line_wiring(self):
        js = (ROOT / "static" / "journal_panel.js").read_text(
            encoding="utf-8")
        self.assertIn("summaryLine", js)
        self.assertIn("state filter ignored for this breakdown", js)
        self.assertIn("textContent", js)
        self.assertNotIn("innerHTML", js)

    def test_docs_explain_summary_scopes_and_doctor_journal(self):
        docs = (ROOT / "DOCS.html").read_text(encoding="utf-8")
        self.assertIn("by-state breakdown", docs)
        self.assertIn("state filter is ignored", docs)
        self.assertIn("scan-cycle journals in both databases", docs)
        self.assertIn("oldest staged", docs)
        index = (ROOT / "tests" / "INDEX.md").read_text(
            encoding="utf-8")
        self.assertIn("test_v25152_bundle_c.py", index)


if __name__ == "__main__":
    unittest.main()
