"""v2.5.150 Bundle C — journal time window + doctor coverage parity.

- Journal time-window filter: ?window=24h|7d|30d on the existing
  GET /api/system/cycles route (route count stays 35), bounding
  started_utc inclusively in database.recent_cycles (the
  cycle_summary_since predicate). Empty/repeated/unknown window is
  a 400, never silently all-time; state+window combine; filtering
  selects rows and never upgrades a cycle's honesty state; the
  filter metadata echoes the exact since_utc bound resolved.
- Panel window chips with aria-pressed, persistence and the Bundle
  A refresh race guard (Node helpers in journal_panel.test.cjs).
- Doctor coverage line: provisional thresholds (single-sourced,
  labelled) + observed gap/sample extremes read through the
  doctor's own read-only URI against --data-dir, with honest
  unavailable states. No writes, no network.
"""
import hashlib
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import database as db
import doctor_cli
import quote_coverage

ROOT = Path(__file__).resolve().parents[1]
TMP = str(Path.home() / "workspace" / ".tmp-v25150" / "work")
NOW = datetime(2026, 12, 11, 12, 0, 0, tzinfo=timezone.utc)


def setUpModule():
    Path(TMP).mkdir(parents=True, exist_ok=True)


def _stamp(moment):
    return moment.astimezone(timezone.utc).isoformat()


class _DbCase(unittest.TestCase):
    def _db(self, folder):
        patchers = [patch.object(db, "DB_PATH",
                                 Path(folder) / "scanner.db"),
                    patch.object(db, "DATA_DIR", Path(folder))]
        for p in patchers:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in patchers])
        db.init_db()

    def _seed(self, folder, rows):
        conn = sqlite3.connect(str(Path(folder) / "scanner.db"))
        for cycle_id, state, started in rows:
            conn.execute(
                "INSERT INTO scan_cycles(cycle_id,state,scan_count,"
                "started_utc,owner,heartbeat_utc) VALUES (?,?,1,?,?,?)",
                (cycle_id, state, _stamp(started), "test",
                 _stamp(started)))
        conn.commit()
        conn.close()


class TestRecentCyclesWindow(_DbCase):
    ROWS = [
        ("c-old", "committed", NOW - timedelta(days=40)),
        ("c-week", "recovered_incomplete", NOW - timedelta(days=6)),
        ("c-day", "committed", NOW - timedelta(hours=23)),
        ("c-now", "staged", NOW),
    ]

    def test_window_bounds_started_utc_inclusively(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed(folder, self.ROWS)
            since = _stamp(NOW - timedelta(hours=24))
            rows = db.recent_cycles(20, since_utc=since)
            self.assertEqual([r["cycle_id"] for r in rows],
                             ["c-now", "c-day"])
            # Inclusive: a bound exactly at a start stamp keeps it.
            rows = db.recent_cycles(20, since_utc=_stamp(NOW))
            self.assertEqual([r["cycle_id"] for r in rows], ["c-now"])
            rows = db.recent_cycles(
                20, since_utc=_stamp(NOW - timedelta(days=30)))
            self.assertEqual([r["cycle_id"] for r in rows],
                             ["c-now", "c-day", "c-week"])

    def test_window_never_upgrades_state_and_combines(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed(folder, self.ROWS + [
                ("c-legacy", "legacy_mystery", NOW)])
            since = _stamp(NOW - timedelta(days=7))
            rows = db.recent_cycles(20, since_utc=since)
            by_id = {r["cycle_id"]: r["state"] for r in rows}
            self.assertEqual(by_id["c-week"], "recovered_incomplete")
            # Legacy rows are selected as-is, never relabelled.
            self.assertEqual(by_id["c-legacy"], "legacy_mystery")
            rows = db.recent_cycles(20, state="committed",
                                    since_utc=since)
            self.assertEqual([r["cycle_id"] for r in rows], ["c-day"])
            # Limit applies after both predicates.
            rows = db.recent_cycles(1, since_utc=since)
            self.assertEqual([r["cycle_id"] for r in rows],
                             ["c-legacy"])

    def test_since_accepts_datetime_and_offsets_normalised(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed(folder, self.ROWS)
            rows = db.recent_cycles(20, since_utc=NOW)
            self.assertEqual([r["cycle_id"] for r in rows], ["c-now"])
            # Same instant written with a +02:00 offset and with Z.
            plus_two = (NOW - timedelta(hours=24)).astimezone(
                timezone(timedelta(hours=2))).isoformat()
            self.assertIn("+02:00", plus_two)
            for bound in (plus_two,
                          _stamp(NOW - timedelta(hours=24))
                          .replace("+00:00", "Z")):
                rows = db.recent_cycles(20, since_utc=bound)
                self.assertEqual([r["cycle_id"] for r in rows],
                                 ["c-now", "c-day"], bound)

    def test_invalid_since_is_an_error_not_unbounded(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed(folder, self.ROWS)
            for bad in ("", "   ", "not-a-date", "2026-12-11",
                        "2026-12-11T12:00:00",  # naive: no timezone
                        12345, 12.5, True, ["2026-12-11T00:00:00Z"]):
                with self.assertRaises(ValueError, msg=repr(bad)):
                    db.recent_cycles(20, since_utc=bad)
            with self.assertRaises(ValueError):
                db.recent_cycles(20, since_utc=datetime(2026, 12, 11))


class TestCyclesRouteWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        cls.client = server.app.test_client()

    def _get(self, query):
        calls = []

        def fake(limit=20, state=None, since_utc=None, offset=0):
            calls.append((limit, state, since_utc))
            return ([{"cycle_id": "x",
                      "state": state or "recovered_incomplete"}],
                    1, {"committed": 1, "committed_after_recovery": 0, "recovered_incomplete": 0, "staged": 0, "other": 0})

        # JSON read seam gained total/by_state in v2.5.152 C
        with patch.object(self.server, "DB_AVAILABLE", True), \
                patch.object(self.server, "recent_cycles_with_summary", fake):
            resp = self.client.get(f"/api/system/cycles{query}")
        return resp, calls

    def test_route_count_now_36(self):
        # v2.5.153 Bundle B added GET /api/webhook/outcomes.
        rules = [r for r in self.server.app.url_map.iter_rules()
                 if r.endpoint != "static"]
        self.assertEqual(len(rules), 36)

    def test_window_resolves_to_since_bound_in_metadata(self):
        before = datetime.now(timezone.utc)
        resp, calls = self._get("?window=7d")
        after = datetime.now(timezone.utc)
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["filter"]["window"], "7d")
        self.assertEqual(payload["filter"]["state"], None)
        since = datetime.fromisoformat(payload["filter"]["since_utc"])
        self.assertLessEqual(before - timedelta(days=7), since)
        self.assertLessEqual(since, after - timedelta(days=7))
        # The bound handed to the DB is the bound reported.
        self.assertEqual(calls, [(20, None,
                                  payload["filter"]["since_utc"])])
        # Filtering never upgrades the row's state.
        self.assertEqual(payload["cycles"][0]["state"],
                         "recovered_incomplete")

    def test_every_window_and_combination_pass_through(self):
        for window, delta in db.JOURNAL_WINDOWS.items():
            resp, calls = self._get(f"?window={window}")
            self.assertEqual(resp.status_code, 200, window)
            since = datetime.fromisoformat(calls[0][2])
            expected = datetime.now(timezone.utc) - delta
            self.assertLess(abs((since - expected).total_seconds()),
                            60, window)
        resp, calls = self._get(
            "?state=staged&window=24h&limit=5")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(calls[0][:2], (5, "staged"))
        self.assertIsNotNone(calls[0][2])
        self.assertEqual(resp.get_json()["filter"]["window"], "24h")

    def test_bad_window_is_400_never_all_time(self):
        for query in ("?window=", "?window=bogus", "?window=24H",
                      "?window=1d", "?window=7", "?window=%207d",
                      "?window=7d&window=24h",
                      "?window=24h&window=24h",
                      "?window=bogus&window=7d"):
            resp, calls = self._get(query)
            self.assertEqual(resp.status_code, 400, query)
            self.assertEqual(calls, [], query)
            self.assertEqual(resp.get_json()["allowed_windows"],
                             list(db.JOURNAL_WINDOWS), query)

    def test_panel_window_chips_cover_every_window(self):
        html = (ROOT / "dashboard.html").read_text(encoding="utf-8")
        for window in db.JOURNAL_WINDOWS:
            self.assertIn(f'data-journal-window="{window}"', html)
        self.assertIn('data-journal-window=""', html)
        self.assertIn('aria-label="Filter scan journal by time '
                      'window"', html)
        js = (ROOT / "static" / "journal_panel.js").read_text(
            encoding="utf-8")
        for window in db.JOURNAL_WINDOWS:
            self.assertIn(f"'{window}'", js)
        self.assertIn("WINDOW_STORAGE_KEY", js)
        self.assertIn("storedFilterWindow", js)
        # The window rides the same race-guarded refresh.
        # v2.5.155 Bundle A (audit M1): the refresh now also
        # passes wantTrends — trends is asked for only every
        # fourth refresh.
        # v2.5.158 Bundle B: the refresh now also passes the
        # paging offset — 20 rows unexpanded, 500 past it.
        # v2.5.160 Bundle A: the refresh now also passes the
        # pinned window bound on later pages.
        self.assertIn("buildCyclesUrl(requestedFilter,"
                      "journalExpanded?500:20,requestedWindow,"
                      "wantTrends,journalExpanded?journalOffset:0,"
                      "journalExpanded&&journalOffset>0?"
                      "pinnedSinceUtc:null)", js)
        self.assertIn("guard.isCurrent(token)", js)


def _coverage_db(folder, rows):
    path = Path(folder) / "scanner.db"
    conn = sqlite3.connect(str(path))
    conn.execute(
        "CREATE TABLE setup_coverage(setup_id INTEGER,"
        "coverage_version INTEGER,state TEXT,sample_count INTEGER,"
        "max_gap_seconds REAL)")
    conn.executemany("INSERT INTO setup_coverage VALUES (?,?,?,?,?)",
                     rows)
    conn.commit()
    conn.close()
    return path


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class TestDoctorCoverageLine(unittest.TestCase):
    def _assert_thresholds(self, line):
        t = quote_coverage.thresholds()
        self.assertIn("provisional coverage thresholds", line["detail"])
        self.assertIn(f"at least {t['min_samples']} samples",
                      line["detail"])
        self.assertIn(f"no gap over {int(t['max_gap_seconds'])}s",
                      line["detail"])
        self.assertIn("not yet validated against a real feed",
                      line["detail"])

    def test_observed_extremes_and_hash_unchanged(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            path = _coverage_db(folder, [
                (1, 1, "observed-crossing", 40, 95.0),
                (2, 1, "insufficient-or-unknown", 1, 7200.0),
                (3, 0, "unknown", 0, 99999.0),  # legacy: excluded
            ])
            before = _sha(path)
            line = doctor_cli.check_coverage(folder)
            self.assertEqual(line["status"], "PASS")
            self.assertEqual(line["check"], "coverage")
            self._assert_thresholds(line)
            self.assertIn("observed over 2 coverage records",
                          line["detail"])
            self.assertIn("largest in-window gap 7200s",
                          line["detail"])
            self.assertIn("fewest samples in a window 1",
                          line["detail"])
            self.assertEqual(_sha(path), before)

    def test_missing_and_empty_database_unavailable_pass(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            line = doctor_cli.check_coverage(
                str(Path(folder) / "nope"))
            self.assertEqual(line["status"], "PASS")
            self._assert_thresholds(line)
            self.assertIn("observed extremes unavailable",
                          line["detail"])
            self.assertIn("no research database yet", line["detail"])
            (Path(folder) / "scanner.db").write_bytes(b"")
            line = doctor_cli.check_coverage(folder)
            self.assertEqual(line["status"], "PASS")
            self.assertIn("no research database yet", line["detail"])

    def test_no_records_and_legacy_only_unavailable_pass(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            _coverage_db(folder, [])
            line = doctor_cli.check_coverage(folder)
            self.assertEqual(line["status"], "PASS")
            self._assert_thresholds(line)
            self.assertIn("no coverage records", line["detail"])
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            _coverage_db(folder, [(1, 0, "unknown", 0, 5.0)])
            line = doctor_cli.check_coverage(folder)
            self.assertEqual(line["status"], "PASS")
            self.assertIn("no coverage records", line["detail"])

    def test_corrupt_and_missing_table_warn_untouched(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            path = Path(folder) / "scanner.db"
            path.write_bytes(b"this is not a sqlite database" * 16)
            before = _sha(path)
            line = doctor_cli.check_coverage(folder)
            self.assertEqual(line["status"], "WARN")
            self._assert_thresholds(line)
            self.assertIn("observed extremes unavailable",
                          line["detail"])
            self.assertIn("left untouched", line["detail"])
            self.assertEqual(_sha(path), before)
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            conn = sqlite3.connect(str(Path(folder) / "scanner.db"))
            conn.execute("CREATE TABLE t (x INTEGER)")
            conn.commit()
            conn.close()
            line = doctor_cli.check_coverage(folder)
            self.assertEqual(line["status"], "WARN")
            self.assertIn("observed extremes unavailable",
                          line["detail"])

    def test_corrupt_values_warn_negative_reports_as_stored(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            _coverage_db(folder, [(1, 1, "error", "many", "wide")])
            line = doctor_cli.check_coverage(folder)
            self.assertEqual(line["status"], "WARN")
            self.assertIn("observed extremes unavailable",
                          line["detail"])
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            # Digest parity: a finite corrupt extreme reports as-is.
            _coverage_db(folder, [(1, 1, "error", 3, -12.5)])
            line = doctor_cli.check_coverage(folder)
            self.assertEqual(line["status"], "PASS")
            self.assertIn("largest in-window gap -12.5s",
                          line["detail"])

    def test_data_dir_is_honoured_and_line_runs(self):
        with tempfile.TemporaryDirectory(dir=TMP) as a, \
                tempfile.TemporaryDirectory(dir=TMP) as b:
            _coverage_db(a, [(1, 1, "observed-crossing", 9, 42.0)])
            _coverage_db(b, [(1, 1, "observed-crossing", 9, 43.0),
                             (2, 1, "observed-crossing", 8, 44.0)])
            self.assertIn("observed over 1 coverage records",
                          doctor_cli.check_coverage(a)["detail"])
            self.assertIn("observed over 2 coverage records",
                          doctor_cli.check_coverage(b)["detail"])
            lines = doctor_cli.run_checks(data_dir=a, port=0)
            coverage = [e for e in lines if e["check"] == "coverage"]
            self.assertEqual(len(coverage), 1)
            self.assertIn("largest in-window gap 42s",
                          coverage[0]["detail"])

    def test_doctor_reads_coverage_itself_read_only(self):
        source = (ROOT / "doctor_cli.py").read_text(encoding="utf-8")
        # The audit's constraint: --data-dir + read-only URI here,
        # not the database module's configured-path helper.
        self.assertNotIn("coverage_observed_stats", source)
        self.assertIn("mode=ro", source)
        self.assertIn("check_coverage(data_dir)", source)


class TestBundleCDocs(unittest.TestCase):
    def test_docs_explain_window_and_doctor_coverage(self):
        docs = (ROOT / "DOCS.html").read_text(encoding="utf-8")
        self.assertIn("Last 24 hours", docs)
        self.assertIn("provisional coverage thresholds", docs)
        self.assertIn("observed", docs)


if __name__ == "__main__":
    unittest.main()
