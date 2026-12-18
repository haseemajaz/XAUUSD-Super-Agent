"""v2.5.144 Bundle A — webhook config completeness (audit W5).

A webhook URL with embedded credentials (http://user:pass@host/…)
passed the http/https + host validation but could never deliver:
urllib keeps the userinfo in Request.host, so a direct connection
attempts a DNS lookup of the literal "user:pass@host" string and a
proxy environment misroutes it the same way. The user saw a
rate-limited *network*-flavoured failure for what is actually a
*configuration* error — the class of misleading failure v2.5.143
Bundle A set out to eliminate, one URL shape further out.

_url_problem now rejects userinfo at both layers: config load
(feature off, one configuration error) and delivery (refused,
never attempted). The rejection names the problem class only —
the credentials themselves must never appear in any log output,
which these tests assert explicitly. Token-in-path URLs (the
common chat/ntfy pattern) are unaffected and still deliver.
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
SECRET = "TOPSECRET"
USERINFO_URLS = [
    "http://alice@127.0.0.1:9/hook",                     # user only
    f"http://alice:{SECRET}@127.0.0.1:9/hook",           # user:pass
    f"https://alice:{SECRET}@hooks.example/hook",        # https
    f"http://alice%40corp.example:p%40ss{SECRET}@127.0.0.1:9/hook",
    f"https://:{SECRET}@hooks.example/hook",             # password only
]


def _pattern():
    p = Pattern(name="EMA Trend Pullback", ptype=PatternType.CHART,
                direction=Direction.BULLISH, confidence=88.4,
                timeframe="M15", timestamp=datetime.now(timezone.utc),
                entry=2400.50, stop_loss=2395.25, take_profit=2410.75,
                notes="probe")
    p._grade = "A"
    return p


class _Receiver:
    """Records POST bodies; used to prove nothing is ever sent."""

    def __init__(self):
        self.bodies = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                outer.bodies.append(self.rfile.read(length))
                self.send_response(200)
                self.end_headers()

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       daemon=True)
        self.thread.start()
        self.host = f"127.0.0.1:{self.server.server_port}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def _capture_logs():
    messages = []
    return messages, patch.object(
        webhook_alerts, "warn_rate_limited",
        lambda key, msg, **kw: messages.append((key, msg)))


class UserinfoValidationTests(unittest.TestCase):
    def test_url_problem_names_credentials(self):
        for url in USERINFO_URLS:
            with self.subTest(url=url):
                problem = webhook_alerts._url_problem(url)
                self.assertIsNotNone(problem)
                self.assertIn("credential", problem.lower())
                # The problem text is log-bound: it must never
                # echo the credentials it complains about.
                self.assertNotIn(SECRET, problem)
                self.assertNotIn("alice", problem)

    def test_config_load_rejects_userinfo_and_stays_off(self):
        for url in USERINFO_URLS:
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
                self.assertIn("credential", config_errors[0].lower())
                # The security half of the fix: no credential
                # string in any captured log output.
                for _, msg in messages:
                    self.assertNotIn(SECRET, msg)
                    self.assertNotIn("alice", msg)
                    self.assertNotIn("p%40ss", msg)

    def test_config_load_rejects_userinfo_env_url(self):
        messages, patcher = _capture_logs()
        with patch.dict(os.environ, {
                "XAUUSD_ALERT_WEBHOOK_URL":
                    f"http://alice:{SECRET}@127.0.0.1:9/hook"}):
            with patcher:
                self.assertEqual(webhook_alerts.configured_url(), "")
        self.assertEqual([k for k, _ in messages],
                         ["webhook-alert-config"])
        self.assertNotIn(SECRET, messages[0][1])


class UserinfoDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.receiver = _Receiver()

    def tearDown(self):
        self.receiver.close()

    def test_deliver_refuses_userinfo_receiver_sees_nothing(self):
        url = f"http://alice:{SECRET}@{self.receiver.host}/hook"
        messages, patcher = _capture_logs()
        with patcher:
            # Must return quietly, like every refused delivery.
            webhook_alerts._deliver(url, PAYLOAD)
        failures = [m for k, m in messages
                    if k == "webhook-alert-delivery"]
        self.assertEqual(len(failures), 1)
        self.assertIn("failed", failures[0])
        self.assertNotIn(SECRET, failures[0])
        self.assertNotIn("alice", failures[0])
        # Refused at validation: no connection was ever attempted.
        self.assertEqual(self.receiver.bodies, [])

    def test_notify_with_userinfo_url_thread_survives(self):
        url = f"http://alice:{SECRET}@{self.receiver.host}/hook"
        messages, patcher = _capture_logs()
        thread_errors = []
        old_hook = threading.excepthook
        threading.excepthook = lambda args: thread_errors.append(args)
        try:
            with patcher:
                self.assertTrue(webhook_alerts.notify_setup_admitted(
                    _pattern(), "XAUUSD", 5, url))
                deadline = time.time() + 5.0
                while time.time() < deadline and not messages:
                    time.sleep(0.02)
        finally:
            threading.excepthook = old_hook
        self.assertEqual(thread_errors, [])
        failures = [m for k, m in messages
                    if k == "webhook-alert-delivery"]
        self.assertEqual(len(failures), 1)
        self.assertNotIn(SECRET, failures[0])
        self.assertEqual(self.receiver.bodies, [])


class TokenInPathTests(unittest.TestCase):
    def setUp(self):
        self.receiver = _Receiver()

    def tearDown(self):
        self.receiver.close()

    def test_token_in_path_config_accepted(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(
                webhook_alerts.configured_url(
                    {"alert_webhook_url": "https://ntfy.sh/mytopic"}),
                "https://ntfy.sh/mytopic")

    def test_token_in_path_delivery_still_works(self):
        url = f"http://{self.receiver.host}/TOPIC_TOKEN"
        messages, patcher = _capture_logs()
        with patcher:
            webhook_alerts._deliver(url, PAYLOAD)
        self.assertEqual(messages, [])
        self.assertEqual(len(self.receiver.bodies), 1)
        self.assertEqual(json.loads(self.receiver.bodies[0]), PAYLOAD)


class DocsWordingTests(unittest.TestCase):
    def test_webhook_docs_state_credentials_rejected_and_proxy(self):
        docs = (ROOT / "DOCS.html").read_text(encoding="utf-8")
        self.assertIn("embedded credentials", docs)
        self.assertIn("token-in-path", docs)
        self.assertIn("proxy environment variables", docs)


if __name__ == "__main__":
    unittest.main()
