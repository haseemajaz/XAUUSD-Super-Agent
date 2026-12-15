"""v2.5.142 FE2 + FE6 — journal surface and first-run doctor.

FE2: the scan-cycle journal gains its first list read
(database.recent_cycles), a read-only GET /api/system/cycles route in
the existing guard posture, and a dashboard panel whose contract is
checked here (rendering itself is Playwright-gated, Bundle U).

FE6: doctor_cli.py pre-flights the environment read-only — the suite
asserts database file hashes are unchanged across doctor runs,
including against a corrupt database (the v2.5.141 F3 probe inverted
into a permanent test).
"""
import hashlib
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import database as db

ROOT = Path(__file__).resolve().parents[1]
TMP = str(Path.home() / "workspace" / ".tmp-v25142b" / "work")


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


class RecentCyclesQueryTests(unittest.TestCase):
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
        # c-after's owner finishes late: truthful committed_after_recovery.
        self.assertEqual(db.commit_cycle("c-after"),
                         "committed_after_recovery")
        db.begin_cycle("c-staged", 5)

    def test_empty_journal_returns_empty_list(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self.assertEqual(db.recent_cycles(), [])
            self.assertEqual(db.cycle_summary_since("2000-01-01"),
                             {"total": 0})

    def test_ordering_limit_and_fields(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed_all_states(folder)
            rows = db.recent_cycles()
            self.assertEqual([r["cycle_id"] for r in rows],
                             ["c-staged", "c-after", "c-recovered",
                              "c-committed"])
            for row in rows:
                for field in ("cycle_id", "state", "scan_count",
                              "started_utc", "committed_utc", "owner",
                              "heartbeat_utc"):
                    self.assertIn(field, row)
            limited = db.recent_cycles(2)
            self.assertEqual([r["cycle_id"] for r in limited],
                             ["c-staged", "c-after"])
            self.assertEqual(db.recent_cycles(0)[0]["cycle_id"], "c-staged")
            self.assertLessEqual(len(db.recent_cycles(10 ** 9)), 500)

    def test_every_journal_state_is_returned(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed_all_states(folder)
            states = {r["cycle_id"]: r["state"] for r in db.recent_cycles()}
            self.assertEqual(states, {
                "c-committed": "committed",
                "c-recovered": "recovered_incomplete",
                "c-after": "committed_after_recovery",
                "c-staged": "staged",
            })

    def test_cycle_summary_since_counts_window(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._seed_all_states(folder)
            summary = db.cycle_summary_since("2000-01-01T00:00:00+00:00")
            self.assertEqual(summary["total"], 4)
            self.assertEqual(summary["committed"], 1)
            self.assertEqual(summary["committed_after_recovery"], 1)
            self.assertEqual(summary["recovered_incomplete"], 1)
            self.assertEqual(summary["staged"], 1)
            future = db.cycle_summary_since("2999-01-01T00:00:00+00:00")
            self.assertEqual(future, {"total": 0})


class CyclesRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        cls.client = server.app.test_client()

    def test_payload_shape_when_available(self):
        rows = [{"cycle_id": "x1", "state": "committed", "scan_count": 2,
                 "started_utc": "2026-11-22T00:00:00+00:00",
                 "committed_utc": "2026-11-22T00:01:00+00:00",
                 "owner": "pid1", "heartbeat_utc": "2026-11-22T00:01:00+00:00"}]
        with patch.object(self.server, "DB_AVAILABLE", True), \
                patch.object(self.server, "recent_cycles_with_summary",
                             # state/since_utc kwargs added v2.5.149/150;
                             # total/by_state return added v2.5.152 C;
                             # offset kwarg added v2.5.158 B
                             lambda limit=20, state=None,
                             since_utc=None, offset=0: (rows, 1, {"committed": 1, "committed_after_recovery": 0, "recovered_incomplete": 0, "staged": 0, "other": 0})) as _:
            resp = self.client.get("/api/system/cycles")
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertEqual(payload["cycles"], rows)
        self.assertEqual(payload["lease_seconds"], 300)
        self.assertIn("generated_at", payload)

    def test_unavailable_db_is_503(self):
        with patch.object(self.server, "DB_AVAILABLE", False):
            resp = self.client.get("/api/system/cycles")
        self.assertEqual(resp.status_code, 503)

    def test_route_is_get_only(self):
        resp = self.client.post("/api/system/cycles")
        self.assertEqual(resp.status_code, 405)

    def test_untrusted_host_is_rejected(self):
        resp = self.client.get("/api/system/cycles",
                               headers={"Host": "evil.example"})
        self.assertEqual(resp.status_code, 403)


class JournalPanelContractTests(unittest.TestCase):
    def test_dashboard_wires_panel_assets_and_markup(self):
        html = (ROOT / "dashboard.html").read_text(encoding="utf-8")
        self.assertIn("/static/journal_panel.css", html)
        self.assertIn("/static/journal_panel.js", html)
        for element_id in ("journal-panel", "journal-heading",
                           "journal-summary", "journal-rows",
                           "journal-empty", "journal-caption",
                           "journal-lease"):
            self.assertIn(f'id="{element_id}"', html)
        self.assertIn("No scan cycles recorded yet", html)

    def test_panel_script_covers_every_state_and_empty_message(self):
        js = (ROOT / "static" / "journal_panel.js").read_text(encoding="utf-8")
        for state in ("committed", "committed_after_recovery",
                      "recovered_incomplete", "staged"):
            self.assertIn(f"'{state}'", js)
        self.assertIn("No scan cycles recorded yet", js)
        self.assertIn("Finished after a restart", js)
        self.assertIn("/api/system/cycles", js)

    def test_panel_css_is_tokens_only(self):
        import re
        css = (ROOT / "static" / "journal_panel.css").read_text(encoding="utf-8")
        self.assertNotIn(":root", css)
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b", css),
                          "hex colour literal in journal_panel.css")
        self.assertIn("var(--green)", css)
        self.assertIn("var(--orange)", css)

    def test_docs_explain_journal_states_and_doctor(self):
        docs = (ROOT / "DOCS.html").read_text(encoding="utf-8")
        self.assertIn('id="journal"', docs)
        self.assertIn("Committed after recovery", docs)
        self.assertIn('id="doctor"', docs)
        self.assertIn("doctor_cli.py", docs)


def _run_doctor(data_dir, *extra):
    env = dict(os.environ)
    proc = subprocess.run(
        [sys.executable, str(ROOT / "doctor_cli.py"),
         "--data-dir", str(data_dir), *extra],
        cwd=ROOT, capture_output=True, text=True, env=env, timeout=120)
    return proc


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _make_db(path, user_version):
    conn = sqlite3.connect(str(path))
    conn.execute("CREATE TABLE t (x INTEGER)")
    conn.execute(f"PRAGMA user_version={user_version}")
    conn.commit()
    conn.close()


class DoctorCliTests(unittest.TestCase):
    def test_fresh_install_warns_but_passes(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            proc = _run_doctor(folder)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("[WARN] database:research", proc.stdout)
            self.assertIn("[WARN] metatrader5", proc.stdout)
            self.assertIn("[PASS] docs", proc.stdout)

    def test_valid_databases_pass_and_hashes_unchanged(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            _make_db(Path(folder) / "scanner.db", db.SCHEMA_VERSION)
            _make_db(Path(folder) / "super_agent.db", 3)
            before = (_sha(Path(folder) / "scanner.db"),
                      _sha(Path(folder) / "super_agent.db"))
            proc = _run_doctor(folder)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("[PASS] database:research", proc.stdout)
            self.assertIn("[PASS] database:ledger", proc.stdout)
            after = (_sha(Path(folder) / "scanner.db"),
                     _sha(Path(folder) / "super_agent.db"))
            self.assertEqual(before, after)

    def test_corrupt_database_fails_closed_and_untouched(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            target = Path(folder) / "scanner.db"
            target.write_bytes(b"this is not a sqlite database" * 16)
            before = _sha(target)
            proc = _run_doctor(folder)
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            self.assertIn("[FAIL] database:research", proc.stdout)
            self.assertIn("snapshot_cli.py restore", proc.stdout)
            self.assertEqual(_sha(target), before)

    def test_newer_schema_fails_with_upgrade_advice(self):
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            _make_db(Path(folder) / "scanner.db", db.SCHEMA_VERSION + 1)
            before = _sha(Path(folder) / "scanner.db")
            proc = _run_doctor(folder)
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            self.assertIn("newer than this build supports", proc.stdout)
            self.assertEqual(_sha(Path(folder) / "scanner.db"), before)


if __name__ == "__main__":
    unittest.main()
