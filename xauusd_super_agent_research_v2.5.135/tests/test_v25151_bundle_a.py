"""v2.5.151 Bundle A — hardening (audit B-L1/B-L2/B-L3 + Info).

B-L1: a 307/308 redirect target is revalidated before the payload
is forwarded — cross-host, https-to-http downgrade and
credential-bearing targets are refused, the outcome log names the
actual target host (host only, never a secret), and a same-host
same-scheme redirect still delivers the body intact.

B-L2: the doctor's read-only SQLite URI percent-quotes the path,
so a data-dir containing ``#``/``%``/spaces opens the real
database, creates no stray file, and cannot false-PASS.

B-L3: a closed WAL database leaves no -shm/-wal sidecars behind
the doctor and reads fine from a read-only directory; a live WAL
is still read through its sidecars. Plus the doctor Info items:
connect timeout= (locked DB must not stall ~5s per probe), NULL
coverage extremes said plainly (not measured 0), huge-gap
formatting, and a directory named scanner.db is not "no database
yet".

Info: explicit --webhook-url is validated at load (usage error,
like --webhook-events) and --webhook-url "" is the documented off
switch overriding the env var; notify_setup_admitted never
raises, like the journal notifies.

Pages guard pinning: exact top-level and job-level permissions,
exact trigger paths, and the exact _site staging write shape (a
non-cp write into _site fails the guard), plus the browser
edition's referrer meta, data: favicon, and README version.
"""
import argparse
import ast
import io
import json
import os
import re
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import doctor_cli
import webhook_alerts

ROOT = Path(__file__).resolve().parents[1]

# v2.5.163 Bundle A — the dispatch path records every outcome in the
# history JSONL under webhook_alerts.DATA_DIR, which defaults to the
# tree's real data/ dir. These tests dispatch to local receivers and
# closed ports, so without this patch a suite run writes synthetic
# records into the real history and can prune genuine operator
# history at the 512 KiB cap (audit L1). The patch stays up for the
# whole module because notify_* dispatches on a daemon thread;
# tearDownModule joins every live webhook-alert delivery thread
# first (v2.5.164 Bundle A), or a straggler (a hanging endpoint
# inside its 5s timeout) would record into the real file after
# the patch lifted.
_TMP_DATA_DIR = None
_DATA_DIR_PATCHER = None


def setUpModule():
    global _TMP_DATA_DIR, _DATA_DIR_PATCHER
    _TMP_DATA_DIR = tempfile.TemporaryDirectory()
    _DATA_DIR_PATCHER = patch.object(
        webhook_alerts, "DATA_DIR", Path(_TMP_DATA_DIR.name))
    _DATA_DIR_PATCHER.start()


def tearDownModule():
    global _TMP_DATA_DIR, _DATA_DIR_PATCHER
    # v2.5.164 Bundle A — deterministic wait: join every live
    # webhook-alert delivery thread before lifting the patch. The
    # old quiet-wait (temp history unchanged for 0.3s) could not
    # distinguish "no more deliveries" from "a delivery still in
    # flight to a hanging endpoint": the delivery times out after
    # 5s, outlives the quiet window, and then records into the
    # real file (audit L1 — one synthetic record escaped during
    # a full baseline run). The shared 8s deadline is comfortably
    # past the 5s delivery timeout.
    deadline = time.monotonic() + 8.0
    for thread in threading.enumerate():
        if thread.name == "webhook-alert":
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            thread.join(timeout=remaining)
    _DATA_DIR_PATCHER.stop()
    _TMP_DATA_DIR.cleanup()
REPO = ROOT.parent
PAYLOAD = {"event": "setup_admitted", "version": 1, "symbol": "XAUUSD"}
URL_ENV = webhook_alerts.ENV_VAR


class _RedirectReceiver:
    """Records hits; /go?to=<url> redirects 307 to that URL,
    /target records and answers 200."""

    def __init__(self):
        self.hits = []
        self.redirect_to = None
        self.redirect_code = 307
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def _go(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                outer.hits.append((self.command, self.path, body))
                if self.path.startswith("/go"):
                    self.send_response(outer.redirect_code)
                    self.send_header("Location", outer.redirect_to)
                    self.end_headers()
                else:
                    self.send_response(200)
                    self.end_headers()

            do_GET = _go
            do_POST = _go

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       daemon=True)
        self.thread.start()
        self.port = self.server.server_port
        self.base = f"http://127.0.0.1:{self.port}"

    def target_hits(self):
        return [h for h in self.hits if h[1].startswith("/target")]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def _capture_warnings():
    messages = []
    return messages, patch.object(
        webhook_alerts, "warn_rate_limited",
        lambda key, msg, **kw: messages.append((key, msg)))


class RedirectRevalidationTests(unittest.TestCase):
    def setUp(self):
        self.receiver = _RedirectReceiver()

    def tearDown(self):
        self.receiver.close()

    def _deliver_via_redirect(self, target, code=307):
        self.receiver.hits.clear()
        self.receiver.redirect_to = target
        self.receiver.redirect_code = code
        messages, patcher = _capture_warnings()
        with patcher:
            result = webhook_alerts._deliver_result(
                f"{self.receiver.base}/go/SECRETTOKEN", PAYLOAD)
        failures = [m for k, m in messages
                    if k == "webhook-alert-delivery"]
        return result, failures

    def test_same_host_redirect_still_delivers_payload(self):
        for code in (307, 308):
            with self.subTest(code=code):
                (delivered, error, host), failures = \
                    self._deliver_via_redirect(
                        f"{self.receiver.base}/target", code)
                self.assertTrue(delivered)
                self.assertIsNone(error)
                self.assertEqual(host, "127.0.0.1")
                self.assertEqual(failures, [])
                hits = self.receiver.target_hits()
                self.assertEqual(len(hits), 1)
                self.assertEqual(hits[0][0], "POST")
                self.assertEqual(json.loads(hits[0][2]), PAYLOAD)

    def test_cross_host_redirect_refused_and_logged(self):
        # localhost is a different host name than 127.0.0.1 even
        # though it reaches the same server: the payload must not
        # be forwarded to a host the user never configured.
        (delivered, _error, host), failures = \
            self._deliver_via_redirect(
                f"http://localhost:{self.receiver.port}"
                "/targetSECRET")
        self.assertFalse(delivered)
        self.assertEqual(host, "localhost")
        self.assertEqual(self.receiver.target_hits(), [])
        self.assertEqual(len(failures), 1)
        self.assertIn("outcome=failed", failures[0])
        self.assertIn("redirect to localhost refused", failures[0])
        self.assertIn("cross-host", failures[0])
        self.assertIn("127.0.0.1", failures[0])
        self.assertNotIn("SECRETTOKEN", failures[0])
        self.assertNotIn("targetSECRET", failures[0])

    def test_credential_bearing_redirect_refused_fast(self):
        started = time.monotonic()
        (delivered, _error, host), failures = \
            self._deliver_via_redirect(
                f"http://user:SECRETPASS@127.0.0.1:"
                f"{self.receiver.port}/target")
        elapsed = time.monotonic() - started
        self.assertFalse(delivered)
        self.assertEqual(host, "127.0.0.1")
        self.assertEqual(self.receiver.target_hits(), [])
        # Refused at revalidation, not after a user:pass@host DNS
        # lookup burns the 5s socket timeout.
        self.assertLess(elapsed, 4.0)
        self.assertEqual(len(failures), 1)
        self.assertIn("not deliverable", failures[0])
        self.assertNotIn("SECRETPASS", failures[0])
        self.assertNotIn("user", failures[0].split("refused")[0]
                         .replace("redirect to 127.0.0.1", ""))

    def test_non_http_redirect_refused(self):
        (delivered, _error, _host), failures = \
            self._deliver_via_redirect("file:///etc/passwd")
        self.assertFalse(delivered)
        self.assertEqual(self.receiver.target_hits(), [])
        self.assertEqual(len(failures), 1)
        self.assertIn("not deliverable", failures[0])
        self.assertNotIn("/etc/passwd", failures[0])

    def test_downgrading_redirect_names_target_host(self):
        (delivered, _error, host), failures = \
            self._deliver_via_redirect(
                f"{self.receiver.base}/target", code=302)
        self.assertFalse(delivered)
        self.assertEqual(host, "127.0.0.1")
        self.assertEqual(self.receiver.target_hits(), [])
        self.assertIn("POST-downgrading redirect (302)", failures[0])

    def test_https_to_http_downgrade_refused(self):
        # Handler-level: a live https origin needs a TLS receiver,
        # so pin the decision directly.
        handler = webhook_alerts._NoDowngradeRedirectHandler()
        req = urllib.request.Request(
            "https://hooks.example.com/SECRETTOKEN",
            data=b"{}", method="POST")
        result = handler.redirect_request(
            req, None, 307, "Temporary Redirect", {},
            "http://hooks.example.com/targetSECRET")
        self.assertIsNone(result)
        self.assertEqual(handler.refused_host, "hooks.example.com")
        self.assertIn("https-to-http downgrade",
                      handler.refused_reason)
        self.assertNotIn("SECRET", handler.refused_reason)

    def test_http_to_https_upgrade_same_host_followed(self):
        handler = webhook_alerts._NoDowngradeRedirectHandler()
        req = urllib.request.Request(
            "http://hooks.example.com/hook", data=b"{}",
            method="POST")
        result = handler.redirect_request(
            req, None, 308, "Permanent Redirect", {},
            "https://hooks.example.com/hook2")
        self.assertIsNotNone(result)
        self.assertEqual(result.get_method(), "POST")
        self.assertEqual(result.data, b"{}")
        self.assertEqual(handler.final_host, "hooks.example.com")


class WebhookUrlArgTests(unittest.TestCase):
    def test_explicit_empty_is_off_switch(self):
        self.assertEqual(webhook_alerts.parse_webhook_url_arg(""), "")
        self.assertEqual(webhook_alerts.parse_webhook_url_arg("  "), "")
        with patch.dict(os.environ,
                        {URL_ENV: "https://env.example/hook"}):
            # Explicit "" overrides the env var; unset config does
            # not; a missing key does not.
            self.assertEqual(webhook_alerts.configured_url(
                {"alert_webhook_url": ""}), "")
            self.assertEqual(webhook_alerts.configured_url(),
                             "https://env.example/hook")
            self.assertEqual(webhook_alerts.configured_url({}),
                             "https://env.example/hook")

    def test_undeliverable_flag_value_rejected_without_echo(self):
        for value in ("file:///etc/passwd",
                      "http://user:SECRETPASS@hooks.example.com/x",
                      "hooks.example.com/SECRETTOKEN",
                      "https://hooks.example.com:99999/SECRETTOKEN"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError) as ctx:
                    webhook_alerts.parse_webhook_url_arg(value)
                self.assertNotIn("SECRET", str(ctx.exception))
                self.assertIn("not deliverable", str(ctx.exception))

    def test_deliverable_flag_value_passes_stripped(self):
        self.assertEqual(
            webhook_alerts.parse_webhook_url_arg(
                "  https://hooks.example.com/x  "),
            "https://hooks.example.com/x")


def _parse_args():
    """scanner.parse_args exec'd standalone (the test_v2516 harness)."""
    source = ROOT / "scanner.py"
    node = next(n for n in ast.parse(source.read_text()).body
                if isinstance(n, ast.FunctionDef)
                and n.name == "parse_args")
    scope = {"argparse": argparse}
    exec(compile(ast.fix_missing_locations(
        ast.Module(body=[node], type_ignores=[])), str(source),
        "exec"), scope)
    return scope["parse_args"]


class ScannerWebhookUrlCliTests(unittest.TestCase):
    def test_invalid_explicit_url_is_usage_error(self):
        parse_args = _parse_args()
        for value in ("file:///etc/passwd",
                      "http://user:SECRETPASS@hooks.example.com/x"):
            stderr = io.StringIO()
            with patch.dict(os.environ, {}, clear=True), \
                    patch.object(sys, "argv",
                                 ["scanner.py", "--webhook-url",
                                  value]), \
                    redirect_stderr(stderr), \
                    self.assertRaises(SystemExit) as ctx:
                parse_args()
            self.assertEqual(ctx.exception.code, 2, value)
            self.assertNotIn("SECRETPASS", stderr.getvalue())

    def test_explicit_empty_url_overrides_env(self):
        parse_args = _parse_args()
        with patch.dict(os.environ,
                        {URL_ENV: "https://env.example/hook"}), \
                patch.object(sys, "argv",
                             ["scanner.py", "--webhook-url", ""]):
            args = parse_args()
        self.assertEqual(args.webhook_url, "")

    def test_help_documents_off_switch(self):
        parse_args = _parse_args()
        stdout = io.StringIO()
        with patch.object(sys, "argv", ["scanner.py", "--help"]), \
                redirect_stdout(stdout), \
                self.assertRaises(SystemExit) as ctx:
            parse_args()
        self.assertEqual(ctx.exception.code, 0)
        self.assertIn("turns webhook alerts off", stdout.getvalue())


class NotifyNeverRaiseTests(unittest.TestCase):
    def test_malformed_pattern_returns_false_not_raise(self):
        self.assertFalse(webhook_alerts.notify_setup_admitted(
            object(), "XAUUSD", 1, "https://hooks.example.com/x"))
        self.assertFalse(webhook_alerts.notify_setup_admitted(
            None, "XAUUSD", 1, "https://hooks.example.com/x"))


def _make_db(path, wal=False, coverage_rows=()):
    conn = sqlite3.connect(path)
    try:
        if wal:
            conn.execute("PRAGMA journal_mode=WAL")
        conn.execute(
            "CREATE TABLE setup_coverage ("
            "coverage_version INTEGER, max_gap_seconds REAL, "
            "sample_count INTEGER)")
        conn.executemany(
            "INSERT INTO setup_coverage VALUES (1, ?, ?)",
            coverage_rows)
        conn.execute("PRAGMA user_version=7")
        conn.commit()
    finally:
        conn.close()


class DoctorUriQuotingTests(unittest.TestCase):
    def test_special_char_paths_open_real_db_create_nothing(self):
        for name in ("with #hash", "with %41 pct", "with %20 pct",
                     "with space", "with ?query"):
            with self.subTest(name=name), \
                    tempfile.TemporaryDirectory() as tmp:
                data_dir = Path(tmp) / name
                data_dir.mkdir()
                _make_db(data_dir / "scanner.db",
                         coverage_rows=[(42.0, 9)])
                before = sorted(p.name for p in Path(tmp).iterdir())
                line = doctor_cli._probe_database(
                    data_dir / "scanner.db", 7, "database:research",
                    "missing", "corrupt")
                self.assertEqual(line["status"], "PASS", line)
                self.assertIn("schema v7", line["detail"])
                coverage = doctor_cli.check_coverage(data_dir)
                self.assertEqual(coverage["status"], "PASS", coverage)
                self.assertIn("largest in-window gap 42s",
                              coverage["detail"])
                # No stray file at a truncated/decoded path.
                self.assertEqual(
                    sorted(p.name for p in Path(tmp).iterdir()), before)


class DoctorWalTests(unittest.TestCase):
    def test_closed_wal_db_leaves_no_sidecars(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            _make_db(data_dir / "scanner.db", wal=True,
                     coverage_rows=[(42.0, 9)])
            self.assertEqual(
                sorted(p.name for p in data_dir.iterdir()),
                ["scanner.db"])
            line = doctor_cli._probe_database(
                data_dir / "scanner.db", 7, "database:research",
                "missing", "corrupt")
            self.assertEqual(line["status"], "PASS", line)
            coverage = doctor_cli.check_coverage(data_dir)
            self.assertEqual(coverage["status"], "PASS", coverage)
            self.assertIn("42s", coverage["detail"])
            self.assertEqual(
                sorted(p.name for p in data_dir.iterdir()),
                ["scanner.db"])

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0,
                     "root ignores directory permission bits")
    def test_readonly_dir_closed_wal_reads_honestly(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            data_dir.mkdir()
            _make_db(data_dir / "scanner.db", wal=True,
                     coverage_rows=[(42.0, 9)])
            os.chmod(data_dir / "scanner.db", 0o444)
            os.chmod(data_dir, 0o555)
            try:
                line = doctor_cli._probe_database(
                    data_dir / "scanner.db", 7, "database:research",
                    "missing", "corrupt")
                coverage = doctor_cli.check_coverage(data_dir)
            finally:
                os.chmod(data_dir, 0o755)
                os.chmod(data_dir / "scanner.db", 0o644)
            self.assertEqual(line["status"], "PASS", line)
            self.assertEqual(coverage["status"], "PASS", coverage)
            self.assertIn("42s", coverage["detail"])

    def test_live_wal_rows_still_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            _make_db(data_dir / "scanner.db", wal=True,
                     coverage_rows=[(10.0, 5)])
            writer = sqlite3.connect(data_dir / "scanner.db")
            try:
                writer.execute(
                    "INSERT INTO setup_coverage VALUES (1, 99.0, 7)")
                writer.commit()
                self.assertGreater(
                    (data_dir / "scanner.db-wal").stat().st_size, 0)
                coverage = doctor_cli.check_coverage(data_dir)
            finally:
                writer.close()
            self.assertEqual(coverage["status"], "PASS", coverage)
            self.assertIn("largest in-window gap 99s",
                          coverage["detail"])


class DoctorInfoTests(unittest.TestCase):
    def test_locked_db_does_not_stall_probes(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            # Delete-journal mode: an EXCLUSIVE writer blocks
            # readers (in WAL mode readers proceed, by design).
            # The hot -journal also forces the locking mode=ro
            # path, where the connect timeout applies.
            _make_db(data_dir / "scanner.db",
                     coverage_rows=[(10.0, 5)])
            writer = sqlite3.connect(data_dir / "scanner.db")
            try:
                writer.execute("BEGIN EXCLUSIVE")
                writer.execute(
                    "INSERT INTO setup_coverage VALUES (1, 1.0, 1)")
                started = time.monotonic()
                line = doctor_cli._probe_database(
                    data_dir / "scanner.db", 7, "database:research",
                    "missing", "corrupt")
                coverage = doctor_cli.check_coverage(data_dir)
                elapsed = time.monotonic() - started
            finally:
                writer.rollback()
                writer.close()
            # Two probes, each bounded by the 1s connect timeout —
            # not sqlite3's 5s default (~10s here, ~15s full run).
            self.assertLess(elapsed, 6.0)
            self.assertEqual(line["status"], "FAIL", line)
            self.assertEqual(coverage["status"], "WARN", coverage)

    def test_null_extremes_not_measured_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            _make_db(data_dir / "scanner.db",
                     coverage_rows=[(None, None)])
            coverage = doctor_cli.check_coverage(data_dir)
            self.assertEqual(coverage["status"], "PASS", coverage)
            self.assertIn("largest in-window gap not recorded (NULL)",
                          coverage["detail"])
            self.assertIn("fewest samples in a window not recorded "
                          "(NULL)", coverage["detail"])
            self.assertNotIn("gap 0s", coverage["detail"])

    def test_mixed_null_and_measured_extremes(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            _make_db(data_dir / "scanner.db",
                     coverage_rows=[(None, 3), (25.0, None)])
            coverage = doctor_cli.check_coverage(data_dir)
            self.assertIn("largest in-window gap 25s",
                          coverage["detail"])
            self.assertIn("fewest samples in a window 3",
                          coverage["detail"])

    def test_huge_gap_formats_sanely(self):
        self.assertEqual(doctor_cli._fmt_number(1e308), "1e+308")
        self.assertEqual(doctor_cli._fmt_number(300.0), "300")
        self.assertEqual(doctor_cli._fmt_number(-5.0), "-5")
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            _make_db(data_dir / "scanner.db",
                     coverage_rows=[(1e308, 2)])
            coverage = doctor_cli.check_coverage(data_dir)
            self.assertIn("gap 1e+308s", coverage["detail"])
            self.assertLess(len(coverage["detail"]), 500)

    def test_directory_as_scanner_db_is_not_no_database_yet(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            (data_dir / "scanner.db").mkdir()
            line = doctor_cli._probe_database(
                data_dir / "scanner.db", 7, "database:research",
                "missing", "corrupt")
            self.assertEqual(line["status"], "FAIL", line)
            self.assertIn("is a directory", line["detail"])
            coverage = doctor_cli.check_coverage(data_dir)
            self.assertEqual(coverage["status"], "WARN", coverage)
            self.assertIn("is a directory", coverage["detail"])
            self.assertNotIn("no research database yet",
                             coverage["detail"])


def _permission_blocks(text):
    """[(indent, {scope: level})] for each permissions: block."""
    lines = text.splitlines()
    blocks = []
    for i, line in enumerate(lines):
        match = re.match(r"^(\s*)permissions:\s*$", line)
        if not match:
            continue
        indent = len(match.group(1))
        scopes = {}
        for follow in lines[i + 1:]:
            entry = re.match(r"^(\s+)([\w-]+):\s*(\S+)\s*$", follow)
            if not entry or len(entry.group(1)) <= indent:
                break
            scopes[entry.group(2)] = entry.group(3)
        blocks.append((indent, scopes))
    return blocks


@unittest.skipUnless((REPO / "README.md").is_file(),
                     "repo layout only (root README not in slim zip)")
class PagesGuardPinningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = (REPO / ".github" / "workflows" /
                     "pages.yml").read_text(encoding="utf-8")
        cls.index = (REPO / "browser_edition" /
                     "index.html").read_text(encoding="utf-8")
        cls.browser_readme = (REPO / "browser_edition" /
                              "README.md").read_text(encoding="utf-8")

    def test_exact_permissions_top_and_job_level(self):
        self.assertNotIn("write-all", self.pages)
        self.assertNotIn("read-all", self.pages)
        blocks = _permission_blocks(self.pages)
        # Exactly two blocks: top-level read-only, and the deploy
        # job's exact least-privilege set. Widening either — or
        # adding a third block — fails here.
        self.assertEqual(blocks, [
            (0, {"contents": "read"}),
            (4, {"contents": "read", "pages": "write",
                 "id-token": "write"}),
        ])

    def test_exact_trigger_paths(self):
        match = re.search(r"^    paths:\n((?:^      - .+\n)+)",
                          self.pages, flags=re.MULTILINE)
        self.assertIsNotNone(match, "trigger paths block missing")
        paths = re.findall(r'^      - "([^"]+)"$', match.group(1),
                           flags=re.MULTILINE)
        self.assertEqual(paths, [
            "browser_edition/index.html",
            "browser_edition/style.css",
            "browser_edition/app.js",
            "browser_edition/research_core.js",
            "browser_edition/CHARTJS_LICENSE.txt",
            "xauusd_super_agent_research_v2.5.135/static/vendor/"
            "chart.umd.js",
            ".github/workflows/pages.yml",
        ])
        # Every quoted path line was captured (no unquoted extras).
        self.assertEqual(
            len(match.group(1).strip().splitlines()), len(paths))

    def test_site_write_shape_is_exactly_the_staging_block(self):
        match = re.search(r"^        run: \|\n((?:^          .+\n)+)",
                          self.pages, flags=re.MULTILINE)
        self.assertIsNotNone(match, "staging run block missing")
        staged_lines = [line.strip() for line in
                        match.group(1).splitlines()]
        # The whole staging script, line for line: any non-cp
        # write into _site (redirection, tee, sed, curl, python…)
        # changes this list and fails the guard, where the old
        # cp-regex + file-count checks could not see content
        # replacement.
        self.assertEqual(staged_lines, [
            "mkdir -p _site",
            "cp browser_edition/index.html _site/index.html",
            "cp browser_edition/style.css _site/style.css",
            "cp browser_edition/app.js _site/app.js",
            "cp browser_edition/research_core.js "
            "_site/research_core.js",
            "cp xauusd_super_agent_research_v2.5.135/static/"
            "vendor/chart.umd.js _site/chart.umd.js",
            "cp browser_edition/CHARTJS_LICENSE.txt "
            "_site/CHARTJS_LICENSE.txt",
            "find _site -type f | sort",
            'test "$(find _site -type f | wc -l)" -eq 6',
        ])
        # And _site appears nowhere else in the workflow except
        # the upload path — no second write surface can hide in
        # another step.
        for line in self.pages.splitlines():
            if "_site" in line and line.strip() not in staged_lines:
                self.assertEqual(line.strip(), "path: _site", line)

    def test_referrer_meta_and_data_favicon(self):
        self.assertIn('<meta name="referrer" content="no-referrer">',
                      self.index)
        self.assertIn('<link rel="icon" href="data:,">', self.index)
        # Both in the head, before the stylesheet they precede.
        self.assertLess(self.index.index('name="referrer"'),
                        self.index.index('rel="stylesheet"'))
        self.assertLess(self.index.index('rel="icon"'),
                        self.index.index('rel="stylesheet"'))

    def test_browser_readme_version_matches_build(self):
        import build_info
        versions = re.findall(r"v(\d+\.\d+\.\d+)",
                              self.browser_readme)
        self.assertTrue(versions, "no version in browser README")
        self.assertEqual(set(versions), {build_info.VERSION})


class DocsContractTests(unittest.TestCase):
    def test_docs_state_redirect_and_off_switch(self):
        docs = (ROOT / "DOCS.html").read_text(encoding="utf-8")
        self.assertIn("cross-host", docs)
        self.assertIn("--webhook-url \"\"", docs)


if __name__ == "__main__":
    unittest.main()
