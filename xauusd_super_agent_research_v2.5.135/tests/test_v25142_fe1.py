"""v2.5.142 FE1 — outbound webhook alerts (setup_admitted only).

The sink is off by default, outbound-only, stdlib-only, and
fire-and-forget: these tests prove the disabled state makes no
network attempt, the enabled state POSTs the documented payload to a
local receiver, the AlertDeduplicator cadence carries over (same
setup twice -> one alert), and a hanging/refusing endpoint can
neither raise into nor delay the alert path.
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
from alerts import AlertDeduplicator, fire_alert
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


def _pattern():
    p = Pattern(name="EMA Trend Pullback", ptype=PatternType.CHART,
                direction=Direction.BULLISH, confidence=88.4,
                timeframe="M15", timestamp=datetime.now(timezone.utc),
                entry=2400.50, stop_loss=2395.25, take_profit=2410.75,
                notes="probe")
    p._grade = "A"
    return p


class _Receiver:
    def __init__(self, hang_seconds=0.0):
        self.bodies = []
        self.hang = hang_seconds
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                if outer.hang:
                    time.sleep(outer.hang)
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
        self.url = f"http://127.0.0.1:{self.server.server_port}/hook/SECRET"

    def wait_for(self, count, timeout=5.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if len(self.bodies) >= count:
                return True
            time.sleep(0.02)
        return len(self.bodies) >= count

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class ConfigTests(unittest.TestCase):
    def test_off_by_default(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(webhook_alerts.configured_url(), "")
            self.assertEqual(webhook_alerts.configured_url({}), "")
            self.assertEqual(
                webhook_alerts.configured_url({"alert_webhook_url": ""}), "")

    def test_env_and_config_resolution(self):
        with patch.dict(os.environ,
                        {"XAUUSD_ALERT_WEBHOOK_URL": "http://env/hook"}):
            self.assertEqual(webhook_alerts.configured_url(),
                             "http://env/hook")
            self.assertEqual(
                webhook_alerts.configured_url(
                    {"alert_webhook_url": "http://cfg/hook"}),
                "http://cfg/hook")

    def test_scanner_wiring_defaults_off(self):
        src = (ROOT / "scanner.py").read_text(encoding="utf-8")
        self.assertIn('"alert_webhook_url": ""', src)
        self.assertIn('"--webhook-url"', src)
        self.assertIn("XAUUSD_ALERT_WEBHOOK_URL", src)


class PayloadTests(unittest.TestCase):
    def test_payload_shape_is_research_data_only(self):
        payload = webhook_alerts.build_setup_admitted_payload(
            _pattern(), "XAUUSD", 42)
        self.assertEqual(payload["event"], "setup_admitted")
        self.assertEqual(payload["symbol"], "XAUUSD")
        self.assertEqual(payload["timeframe"], "M15")
        self.assertEqual(payload["pattern"], "EMA Trend Pullback")
        self.assertEqual(payload["signal"], "BUY")
        self.assertEqual(payload["grade"], "A")
        self.assertEqual(payload["confidence"], 88.4)
        self.assertEqual(payload["entry"], 2400.50)
        self.assertEqual(payload["stop_loss"], 2395.25)
        self.assertEqual(payload["take_profit"], 2410.75)
        self.assertEqual(payload["paper_trade_id"], 42)
        self.assertIn("not an order", payload["note"])


class DeliveryTests(unittest.TestCase):
    def test_no_url_means_no_dispatch(self):
        self.assertFalse(webhook_alerts.notify_setup_admitted(
            _pattern(), "XAUUSD", 1, ""))
        self.assertFalse(webhook_alerts.notify_setup_admitted(
            _pattern(), "XAUUSD", 1, None))

    def test_enabled_posts_documented_payload(self):
        receiver = _Receiver()
        try:
            self.assertTrue(webhook_alerts.notify_setup_admitted(
                _pattern(), "XAUUSD", 7, receiver.url))
            self.assertTrue(receiver.wait_for(1))
            payload = json.loads(receiver.bodies[0])
            self.assertEqual(payload["event"], "setup_admitted")
            self.assertEqual(payload["paper_trade_id"], 7)
            self.assertEqual(payload["grade"], "A")
        finally:
            receiver.close()

    def test_fire_alert_without_webhook_makes_no_request(self):
        receiver = _Receiver()
        try:
            fire_alert(_pattern(), sound=False, desktop=False)
            time.sleep(0.3)
            self.assertEqual(receiver.bodies, [])
        finally:
            receiver.close()

    def test_dedupe_parity_same_setup_twice_one_alert(self):
        receiver = _Receiver()
        try:
            dedup = AlertDeduplicator(cooldown_minutes=15)
            pattern = _pattern()
            for _ in range(2):
                # The scanner's exact sequence: gate on can_alert,
                # register at admission, then fire every sink.
                if dedup.can_alert(pattern):
                    dedup.register(pattern)
                    fire_alert(pattern, sound=False, desktop=False,
                               webhook_url=receiver.url, symbol="XAUUSD",
                               trade_id=9)
            self.assertTrue(receiver.wait_for(1))
            time.sleep(0.3)
            self.assertEqual(len(receiver.bodies), 1)
        finally:
            receiver.close()

    def test_hanging_endpoint_never_delays_the_caller(self):
        receiver = _Receiver(hang_seconds=30.0)
        try:
            started = time.time()
            self.assertTrue(webhook_alerts.notify_setup_admitted(
                _pattern(), "XAUUSD", 3, receiver.url))
            self.assertLess(time.time() - started, 2.0)
        finally:
            receiver.close()

    def test_refusing_endpoint_never_raises(self):
        # Direct delivery to a closed port: returns quietly.
        webhook_alerts._deliver("http://127.0.0.1:9/hook/SECRET",
                                {"event": "setup_admitted"})
        # And through fire_alert, the scan-facing path.
        fire_alert(_pattern(), sound=False, desktop=False,
                   webhook_url="http://127.0.0.1:9/hook/SECRET",
                   symbol="XAUUSD", trade_id=4)

    def test_failure_logging_never_leaks_the_full_url(self):
        messages = []
        with patch.object(webhook_alerts, "warn_rate_limited",
                          lambda key, msg, **kw: messages.append(msg)):
            webhook_alerts._deliver("http://127.0.0.1:9/hook/SECRETTOKEN",
                                    {"event": "setup_admitted"})
        self.assertEqual(len(messages), 1)
        self.assertIn("127.0.0.1", messages[0])
        self.assertNotIn("SECRETTOKEN", messages[0])
        self.assertNotIn("/hook/", messages[0])


if __name__ == "__main__":
    unittest.main()
