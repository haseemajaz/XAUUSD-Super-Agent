"""v2.5.143 Bundle A — webhook delivery honesty (audit W1, W2, W3/W4).

W1: a redirect that would downgrade the webhook POST to a GET
(301/302/303) must surface as a logged delivery failure, never as
a silent success with the payload dropped; method-preserving
307/308 redirects are followed with the body intact.

W2: a malformed or non-http(s) URL is a configuration error —
logged at config load (feature off) and refused at delivery —
never an exception. _deliver is exercised directly for the whole
battery because a raise there is exactly what used to kill the
delivery thread with a stderr traceback; the notify-path test
additionally proves the thread leaves threading.excepthook alone.

W3/W4 are documentation corrections; the DOCS contract assertions
at the end pin the corrected timeout and restart-duplicate
sentences so the wording cannot silently regress.
"""
import json
import os
import tempfile
import threading
import time
import unittest
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import webhook_alerts
from patterns import Direction, Pattern, PatternType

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
PAYLOAD = {"event": "setup_admitted", "version": 1, "symbol": "XAUUSD"}


def _pattern():
    p = Pattern(name="EMA Trend Pullback", ptype=PatternType.CHART,
                direction=Direction.BULLISH, confidence=88.4,
                timeframe="M15", timestamp=datetime.now(timezone.utc),
                entry=2400.50, stop_loss=2395.25, take_profit=2410.75,
                notes="probe")
    p._grade = "A"
    return p


class _RedirectReceiver:
    """Records every hit as (method, path, body); /rNNN redirects
    to /target, which also records."""

    def __init__(self):
        self.hits = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def _go(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                outer.hits.append((self.command, self.path, body))
                if self.path.startswith("/r") and self.path[2:].isdigit():
                    self.send_response(int(self.path[2:]))
                    self.send_header("Location", "/target")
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
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def target_hits(self):
        return [h for h in self.hits if h[1] == "/target"]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def _capture_logs():
    messages = []
    return messages, patch.object(
        webhook_alerts, "warn_rate_limited",
        lambda key, msg, **kw: messages.append((key, msg)))


class RedirectHonestyTests(unittest.TestCase):
    def setUp(self):
        self.receiver = _RedirectReceiver()

    def tearDown(self):
        self.receiver.close()

    def test_downgrading_redirects_are_logged_failures(self):
        for code in (301, 302, 303):
            with self.subTest(code=code):
                self.receiver.hits.clear()
                messages, patcher = _capture_logs()
                with patcher:
                    webhook_alerts._deliver(
                        f"{self.receiver.base}/r{code}", PAYLOAD)
                failures = [m for k, m in messages
                            if k == "webhook-alert-delivery"]
                self.assertEqual(len(failures), 1)
                self.assertIn("failed", failures[0])
                # The downgrade was refused: nothing reached /target,
                # so no empty GET could masquerade as a delivery.
                self.assertEqual(self.receiver.target_hits(), [])
                self.assertEqual(len(self.receiver.hits), 1)

    def test_method_preserving_redirects_deliver_the_payload(self):
        for code in (307, 308):
            with self.subTest(code=code):
                self.receiver.hits.clear()
                messages, patcher = _capture_logs()
                with patcher:
                    webhook_alerts._deliver(
                        f"{self.receiver.base}/r{code}", PAYLOAD)
                self.assertEqual(messages, [])
                hits = self.receiver.target_hits()
                self.assertEqual(len(hits), 1)
                method, _, body = hits[0]
                self.assertEqual(method, "POST")
                self.assertEqual(json.loads(body), PAYLOAD)


class MalformedUrlTests(unittest.TestCase):
    BAD_URLS = [
        "example.com/hook",            # scheme-less
        "://bad",                      # garbage
        "file:///etc/passwd",          # non-http scheme
        "ftp://127.0.0.1/hook",        # non-http scheme
        "http://[::1/hook",            # bad IPv6 literal
        "http://",                     # hostless
        "",                            # empty
    ]

    def test_deliver_never_raises_and_logs_each_failure(self):
        for url in self.BAD_URLS:
            with self.subTest(url=url):
                messages, patcher = _capture_logs()
                with patcher:
                    # Must return quietly: a raise here is what
                    # killed the delivery thread in W2.
                    webhook_alerts._deliver(url, PAYLOAD)
                failures = [m for k, m in messages
                            if k == "webhook-alert-delivery"]
                self.assertEqual(len(failures), 1)
                self.assertIn("failed", failures[0])

    def test_config_load_rejects_bad_urls_and_stays_off(self):
        for url in self.BAD_URLS:
            if not url:
                continue
            with self.subTest(url=url):
                messages, patcher = _capture_logs()
                with patcher:
                    resolved = webhook_alerts.configured_url(
                        {"alert_webhook_url": url})
                self.assertEqual(resolved, "")
                config_errors = [m for k, m in messages
                                 if k == "webhook-alert-config"]
                self.assertEqual(len(config_errors), 1)
                self.assertIn("not deliverable", config_errors[0])

    def test_config_load_rejects_bad_env_url(self):
        messages, patcher = _capture_logs()
        with patch.dict(os.environ,
                        {"XAUUSD_ALERT_WEBHOOK_URL": "file:///tmp/x"}):
            with patcher:
                self.assertEqual(webhook_alerts.configured_url(), "")
        self.assertEqual([k for k, _ in messages],
                         ["webhook-alert-config"])

    def test_config_load_accepts_http_and_https(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(
                webhook_alerts.configured_url(
                    {"alert_webhook_url": "https://hooks.example/x"}),
                "https://hooks.example/x")
            self.assertEqual(
                webhook_alerts.configured_url(
                    {"alert_webhook_url": "http://127.0.0.1:9/h"}),
                "http://127.0.0.1:9/h")

    def test_config_error_never_echoes_url_secrets(self):
        messages, patcher = _capture_logs()
        with patcher:
            webhook_alerts.configured_url(
                {"alert_webhook_url":
                 "gopher://user:SECRETTOKEN@127.0.0.1/hook"})
        self.assertEqual(len(messages), 1)
        self.assertNotIn("SECRETTOKEN", messages[0][1])
        self.assertNotIn("/hook", messages[0][1])

    def test_notify_with_malformed_url_logs_and_thread_survives(self):
        messages, patcher = _capture_logs()
        thread_errors = []
        old_hook = threading.excepthook
        threading.excepthook = lambda args: thread_errors.append(args)
        try:
            with patcher:
                self.assertTrue(webhook_alerts.notify_setup_admitted(
                    _pattern(), "XAUUSD", 5, "example.com/hook"))
                deadline = time.time() + 5.0
                while time.time() < deadline and not messages:
                    time.sleep(0.02)
        finally:
            threading.excepthook = old_hook
        self.assertEqual(thread_errors, [])
        failures = [m for k, m in messages
                    if k == "webhook-alert-delivery"]
        self.assertEqual(len(failures), 1)


class DocsWordingTests(unittest.TestCase):
    def test_webhook_docs_state_socket_timeout_and_restart_duplicate(self):
        docs = (ROOT / "DOCS.html").read_text(encoding="utf-8")
        self.assertIn("5-second socket timeout", docs)
        self.assertIn("restarts within the cooldown", docs)
        self.assertIn("301/302/303", docs)


if __name__ == "__main__":
    unittest.main()
