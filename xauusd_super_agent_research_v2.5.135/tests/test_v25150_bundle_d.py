"""v2.5.150 Bundle D — webhook operability.

Per-event toggles (--webhook-events / $XAUUSD_ALERT_WEBHOOK_EVENTS,
default all-on, gate inside notify_* so all five call sites are
covered), scanner.py --webhook-test (labelled synchronous ping,
not in doctor, not gated by the toggles, same URL validation /
credential rejection / redirect refusal), and INFO outcome
logging (delivered / skipped / failed, host-only). No history
view, schema or route.
"""
import argparse
import ast
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import doctor_cli
import webhook_alerts
from alerts import fire_alert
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
ALL = frozenset(webhook_alerts.ALL_EVENTS)
URL_ENV = "XAUUSD_ALERT_WEBHOOK_URL"
EVENTS_ENV = "XAUUSD_ALERT_WEBHOOK_EVENTS"


def _pattern():
    p = Pattern(name="EMA Trend Pullback", ptype=PatternType.CHART,
                direction=Direction.BULLISH, confidence=88.4,
                timeframe="M15", timestamp=datetime.now(timezone.utc),
                entry=2400.50, stop_loss=2395.25, take_profit=2410.75,
                notes="probe")
    p._grade = "A"
    return p


class _Receiver:
    """Local webhook receiver; optionally answers POSTs with a
    redirect to /elsewhere (and records any GET that follows)."""

    def __init__(self, redirect_code=None):
        self.bodies = []
        self.gets = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length)
                if (redirect_code is not None
                        and self.path != "/elsewhere"):
                    self.send_response(redirect_code)
                    self.send_header("Location", "/elsewhere")
                    self.end_headers()
                    return
                outer.bodies.append(body)
                self.send_response(200)
                self.end_headers()

            def do_GET(self):
                outer.gets.append(self.path)
                self.send_response(200)
                self.end_headers()

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       daemon=True)
        self.thread.start()
        self.url = (f"http://127.0.0.1:{self.server.server_port}"
                    "/hook/SECRETTOKEN")

    def wait_for(self, count, timeout=5.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if len(self.bodies) >= count:
                return True
            time.sleep(0.02)
        return len(self.bodies) >= count

    def payloads(self):
        return [json.loads(b) for b in self.bodies]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class _LogCapture:
    """Stand-in for webhook_alerts._LOGGER recording INFO lines."""

    def __init__(self):
        self.infos = []

    def info(self, message):
        self.infos.append(message)


class ParseEventSelectionTests(unittest.TestCase):
    def test_valid_forms(self):
        parse = webhook_alerts.parse_event_selection
        self.assertEqual(parse("setup_admitted"),
                         frozenset({"setup_admitted"}))
        self.assertEqual(
            parse("setup_admitted, cycle_withheld ,cycle_recovered"),
            ALL)
        # Case-insensitive, whitespace-tolerant.
        self.assertEqual(parse(" Cycle_Withheld "),
                         frozenset({"cycle_withheld"}))
        self.assertEqual(parse(["cycle_recovered", "setup_admitted"]),
                         frozenset({"cycle_recovered",
                                    "setup_admitted"}))
        self.assertEqual(parse(ALL), ALL)
        # Already-resolved "all off" state parses to itself.
        self.assertEqual(parse(frozenset()), frozenset())

    def test_invalid_forms_raise(self):
        parse = webhook_alerts.parse_event_selection
        for bad in ("", "   ", [], (), "setup_admitted,,cycle_withheld",
                    "setup_admitted,", ",setup_admitted",
                    "setup_admitted,setup_admitted",
                    "SETUP_ADMITTED,setup_admitted",
                    "bogus_event", "webhook_test", "all", "none",
                    42, None, ["setup_admitted", 42]):
            with self.assertRaises(ValueError, msg=repr(bad)):
                parse(bad)

    def test_unknown_token_is_never_echoed(self):
        # A URL pasted into the events variable must not leak.
        secret = "https://hooks.example.com/services/SECRETTOKEN"
        with self.assertRaises(ValueError) as ctx:
            webhook_alerts.parse_event_selection(secret)
        self.assertNotIn("SECRETTOKEN", str(ctx.exception))
        self.assertIn("setup_admitted", str(ctx.exception))


class ConfiguredEventsTests(unittest.TestCase):
    def test_default_all_on(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(webhook_alerts.configured_events(), ALL)
            self.assertEqual(
                webhook_alerts.configured_events({}), ALL)
            self.assertEqual(webhook_alerts.configured_events(
                {"alert_webhook_events": None}), ALL)
        # Blank env var = not configured, like the URL variable.
        self.assertEqual(webhook_alerts.configured_events(
            env={EVENTS_ENV: "  "}), ALL)

    def test_env_subset_and_config_precedence(self):
        env = {EVENTS_ENV: "cycle_withheld"}
        self.assertEqual(webhook_alerts.configured_events(env=env),
                         frozenset({"cycle_withheld"}))
        # Explicit config (the parsed flag) wins over the env var.
        with patch.dict(os.environ, env):
            self.assertEqual(
                webhook_alerts.configured_events(
                    {"alert_webhook_events":
                     frozenset({"setup_admitted"})}),
                frozenset({"setup_admitted"}))
            self.assertEqual(
                webhook_alerts.configured_events(
                    {"alert_webhook_events": "cycle_recovered"}),
                frozenset({"cycle_recovered"}))

    def test_invalid_selection_disables_all_and_warns(self):
        messages = []
        with patch.object(webhook_alerts, "warn_rate_limited",
                          lambda key, msg, **kw: messages.append(msg)):
            self.assertEqual(webhook_alerts.configured_events(
                env={EVENTS_ENV: "setup_admitted,bogusSECRET"}),
                frozenset())
            self.assertEqual(webhook_alerts.configured_events(
                {"alert_webhook_events": ""}), frozenset())
        self.assertEqual(len(messages), 2)
        for message in messages:
            self.assertIn("webhook alerts are off", message)
            self.assertNotIn("bogusSECRET", message)


class GatingTests(unittest.TestCase):
    def setUp(self):
        webhook_alerts._withheld_last_dispatch = None
        self.receiver = _Receiver()
        self.log = _LogCapture()
        patcher = patch.object(webhook_alerts, "_LOGGER", self.log)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.receiver.close)

    def test_each_event_gated_by_toggle(self):
        only_setup = frozenset({"setup_admitted"})
        self.assertFalse(webhook_alerts.notify_cycle_withheld(
            2, "scanner.db", self.receiver.url, events=only_setup))
        self.assertFalse(webhook_alerts.notify_cycle_recovered(
            "c1", "scanner.db", self.receiver.url, events=only_setup))
        time.sleep(0.3)
        self.assertEqual(self.receiver.bodies, [])
        skipped = [m for m in self.log.infos
                   if "outcome=skipped" in m]
        self.assertEqual(len(skipped), 2)
        self.assertIn("cycle_withheld", skipped[0])
        self.assertIn("cycle_recovered", skipped[1])
        for message in skipped:
            self.assertIn("127.0.0.1", message)
            self.assertNotIn("SECRETTOKEN", message)
        # The enabled event still dispatches.
        self.assertTrue(webhook_alerts.notify_setup_admitted(
            _pattern(), "XAUUSD", 7, self.receiver.url,
            events=only_setup))
        self.assertTrue(self.receiver.wait_for(1))
        self.assertEqual(self.receiver.payloads()[0]["event"],
                         "setup_admitted")

    def test_setup_gated_and_fire_alert_passes_selection(self):
        journal_only = frozenset({"cycle_withheld", "cycle_recovered"})
        fire_alert(_pattern(), sound=False, desktop=False,
                   webhook_url=self.receiver.url,
                   webhook_events=journal_only,
                   symbol="XAUUSD", trade_id=9)
        time.sleep(0.3)
        self.assertEqual(self.receiver.bodies, [])
        self.assertTrue(any("setup_admitted outcome=skipped" in m
                            for m in self.log.infos))

    def test_default_all_on_back_compatible(self):
        # Keep loopback proxy bypass: opener captured proxy at import,
        # NO_PROXY is read per request by delivery threads.
        with patch.dict(os.environ,
                        {"NO_PROXY": "127.0.0.1",
                         "no_proxy": "127.0.0.1"}, clear=True):
            self.assertTrue(webhook_alerts.notify_setup_admitted(
                _pattern(), "XAUUSD", 1, self.receiver.url))
            self.assertTrue(webhook_alerts.notify_cycle_withheld(
                1, "scanner.db", self.receiver.url))
            self.assertTrue(webhook_alerts.notify_cycle_recovered(
                "c2", "scanner.db", self.receiver.url))
            self.assertTrue(self.receiver.wait_for(3))
        self.assertEqual(
            {p["event"] for p in self.receiver.payloads()},
            set(webhook_alerts.ALL_EVENTS))

    def test_env_selection_gates_when_no_flag(self):
        with patch.dict(os.environ,
                        {EVENTS_ENV: "cycle_recovered"}):
            self.assertFalse(webhook_alerts.notify_setup_admitted(
                _pattern(), "XAUUSD", 1, self.receiver.url))
            self.assertTrue(webhook_alerts.notify_cycle_recovered(
                "c3", "scanner.db", self.receiver.url))
        self.assertTrue(self.receiver.wait_for(1))
        time.sleep(0.3)
        self.assertEqual(len(self.receiver.bodies), 1)

    def test_invalid_selection_never_dispatches(self):
        messages = []
        with patch.object(webhook_alerts, "warn_rate_limited",
                          lambda key, msg, **kw: messages.append(msg)):
            self.assertFalse(webhook_alerts.notify_setup_admitted(
                _pattern(), "XAUUSD", 1, self.receiver.url,
                events="setup_admitted,bogus"))
        time.sleep(0.3)
        self.assertEqual(self.receiver.bodies, [])
        self.assertTrue(messages)

    def test_no_url_stays_silent(self):
        self.assertFalse(webhook_alerts.notify_setup_admitted(
            _pattern(), "XAUUSD", 1, "",
            events=frozenset({"cycle_withheld"})))
        self.assertEqual(self.log.infos, [])

    def test_skipped_withheld_does_not_consume_throttle(self):
        self.assertFalse(webhook_alerts.notify_cycle_withheld(
            3, "scanner.db", self.receiver.url,
            events=frozenset({"setup_admitted"})))
        # Immediately enabling it dispatches: the skip above did
        # not start the five-minute throttle window.
        self.assertTrue(webhook_alerts.notify_cycle_withheld(
            3, "scanner.db", self.receiver.url, events=ALL))
        self.assertTrue(self.receiver.wait_for(1))


class OutcomeLogTests(unittest.TestCase):
    def test_delivered_info_line_host_only(self):
        receiver = _Receiver()
        log = _LogCapture()
        try:
            with patch.object(webhook_alerts, "_LOGGER", log):
                self.assertTrue(webhook_alerts._deliver(
                    receiver.url, {"event": "setup_admitted"}))
        finally:
            receiver.close()
        self.assertEqual(len(log.infos), 1)
        self.assertIn("setup_admitted outcome=delivered", log.infos[0])
        self.assertIn("127.0.0.1", log.infos[0])
        self.assertNotIn("SECRETTOKEN", log.infos[0])

    def test_failed_warn_line_host_only(self):
        messages = []
        with patch.object(webhook_alerts, "warn_rate_limited",
                          lambda key, msg, **kw: messages.append(msg)):
            self.assertFalse(webhook_alerts._deliver(
                "http://127.0.0.1:9/hook/SECRETTOKEN",
                {"event": "cycle_recovered"}))
        self.assertEqual(len(messages), 1)
        self.assertIn("cycle_recovered outcome=failed", messages[0])
        self.assertNotIn("SECRETTOKEN", messages[0])


class WebhookTestPingTests(unittest.TestCase):
    def _run(self, url, **kwargs):
        lines = []
        code = webhook_alerts.run_webhook_test(
            url, out=lines.append, **kwargs)
        return code, "\n".join(lines)

    def test_success_labelled_payload_and_exit_0(self):
        receiver = _Receiver()
        try:
            code, output = self._run(receiver.url, env={})
        finally:
            receiver.close()
        self.assertEqual(code, 0)
        self.assertEqual(len(receiver.bodies), 1)
        payload = receiver.payloads()[0]
        self.assertEqual(payload["event"], "webhook_test")
        self.assertTrue(payload["test"])
        self.assertEqual(payload["enabled_events"],
                         list(webhook_alerts.ALL_EVENTS))
        self.assertIn("not an order", payload["note"])
        self.assertIn("outcome=delivered", output)
        self.assertIn("127.0.0.1", output)
        self.assertNotIn("SECRETTOKEN", output)

    def test_toggles_do_not_gate_the_ping(self):
        receiver = _Receiver()
        try:
            code, output = self._run(
                receiver.url,
                events=frozenset({"cycle_withheld"}))
        finally:
            receiver.close()
        self.assertEqual(code, 0)
        payload = receiver.payloads()[0]
        self.assertEqual(payload["enabled_events"], ["cycle_withheld"])
        self.assertIn("do not gate", output)
        self.assertIn("cycle_withheld", output)

    def test_invalid_env_selection_warns_but_still_sends(self):
        receiver = _Receiver()
        try:
            code, output = self._run(
                receiver.url, env={EVENTS_ENV: "bogusSECRET"})
        finally:
            receiver.close()
        self.assertEqual(code, 0)
        self.assertIn("invalid", output)
        self.assertIn("would all stay off", output)
        self.assertNotIn("bogusSECRET", output)
        # Payload must not claim a configuration not in effect.
        self.assertNotIn("enabled_events", receiver.payloads()[0])

    def test_delivery_failure_exit_1(self):
        code, output = self._run(
            "http://127.0.0.1:9/hook/SECRETTOKEN", env={})
        self.assertEqual(code, 1)
        self.assertIn("outcome=failed", output)
        self.assertNotIn("SECRETTOKEN", output)

    def test_downgrade_redirect_refused_exit_1(self):
        receiver = _Receiver(redirect_code=302)
        try:
            code, output = self._run(receiver.url, env={})
            time.sleep(0.3)
            self.assertEqual(receiver.gets, [])
            self.assertEqual(receiver.bodies, [])
        finally:
            receiver.close()
        self.assertEqual(code, 1)
        self.assertIn("outcome=failed", output)

    def test_method_preserving_redirect_followed(self):
        receiver = _Receiver(redirect_code=307)
        try:
            code, _output = self._run(receiver.url, env={})
            self.assertEqual(receiver.gets, [])
            self.assertEqual(len(receiver.bodies), 1)
            self.assertEqual(receiver.payloads()[0]["event"],
                             "webhook_test")
        finally:
            receiver.close()
        self.assertEqual(code, 0)

    def test_credential_and_invalid_url_exit_2_nothing_sent(self):
        receiver = _Receiver()
        try:
            port = receiver.server.server_port
            for url in (f"http://user:hunter2@127.0.0.1:{port}/hook",
                        "file:///etc/passwd", "not-a-url", "", None):
                code, output = self._run(url, env={})
                self.assertEqual(code, 2, url)
                self.assertIn("nothing sent", output)
                self.assertNotIn("hunter2", output)
            time.sleep(0.3)
            self.assertEqual(receiver.bodies, [])
        finally:
            receiver.close()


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


class ScannerCliTests(unittest.TestCase):
    def test_defaults(self):
        parse_args = _parse_args()
        with patch.dict(os.environ, {}, clear=True), \
                patch.object(sys, "argv", ["scanner.py"]):
            args = parse_args()
        self.assertIsNone(args.webhook_events)
        self.assertFalse(args.webhook_test)
        self.assertEqual(args.webhook_url, "")

    def test_events_flag_parses_and_beats_env(self):
        parse_args = _parse_args()
        env = {EVENTS_ENV: "cycle_withheld",
               URL_ENV: "http://env.example/hook"}
        with patch.dict(os.environ, env), patch.object(sys, "argv", [
                "scanner.py", "--webhook-events",
                "setup_admitted,cycle_recovered"]):
            args = parse_args()
        self.assertEqual(args.webhook_events,
                         frozenset({"setup_admitted",
                                    "cycle_recovered"}))
        # URL still resolves from the env var by default.
        self.assertEqual(args.webhook_url, "http://env.example/hook")
        # Resolved selection: flag wins over env.
        self.assertEqual(
            webhook_alerts.configured_events(
                {"alert_webhook_events": args.webhook_events}),
            args.webhook_events)

    def test_webhook_test_flag_parses(self):
        parse_args = _parse_args()
        with patch.dict(os.environ, {}, clear=True), \
                patch.object(sys, "argv",
                             ["scanner.py", "--webhook-test",
                              "--webhook-url",
                              "https://hooks.example.com/x"]):
            args = parse_args()
        self.assertTrue(args.webhook_test)
        self.assertEqual(args.webhook_url,
                         "https://hooks.example.com/x")

    def test_invalid_events_flag_is_usage_error(self):
        parse_args = _parse_args()
        for value in ("bogusSECRET", "", "setup_admitted,",
                      "setup_admitted,setup_admitted",
                      "webhook_test"):
            stderr = io.StringIO()
            with patch.dict(os.environ, {}, clear=True), \
                    patch.object(sys, "argv",
                                 ["scanner.py", "--webhook-events",
                                  value]), \
                    redirect_stderr(stderr), \
                    self.assertRaises(SystemExit) as ctx:
                parse_args()
            self.assertEqual(ctx.exception.code, 2, value)
            self.assertNotIn("bogusSECRET", stderr.getvalue())

    def test_help_documents_both_flags(self):
        parse_args = _parse_args()
        stdout = io.StringIO()
        with patch.object(sys, "argv", ["scanner.py", "--help"]), \
                redirect_stdout(stdout), \
                self.assertRaises(SystemExit) as ctx:
            parse_args()
        self.assertEqual(ctx.exception.code, 0)
        help_text = stdout.getvalue()
        self.assertIn("--webhook-events", help_text)
        self.assertIn("--webhook-test", help_text)
        self.assertIn(EVENTS_ENV, help_text)

    def test_wiring_pins(self):
        scanner = (ROOT / "scanner.py").read_text(encoding="utf-8")
        server = (ROOT / "server.py").read_text(encoding="utf-8")
        alerts = (ROOT / "alerts.py").read_text(encoding="utf-8")
        # Config plumbing.
        self.assertIn('"alert_webhook_events": None,', scanner)
        self.assertIn('"alert_webhook_events": args.webhook_events,',
                      scanner)
        # All three scanner call sites pass the selection; the
        # setup site goes through fire_alert.
        self.assertEqual(scanner.count('"alert_webhook_events")'), 3)
        self.assertIn("webhook_events=self.cfg.get(", scanner)
        self.assertIn("events=webhook_events", alerts)
        # Both web-app call sites resolve the env selection.
        self.assertEqual(server.count("events=configured_events()"), 2)
        # --webhook-test runs before the MT5 availability exit, so
        # it needs neither MT5 nor the scanner lease.
        self.assertLess(scanner.index("if args.webhook_test:"),
                        scanner.index("if not MT5_AVAILABLE:"))


class DoctorWebhookTests(unittest.TestCase):
    def test_subset_reflected_with_disabled_named(self):
        line = doctor_cli.check_webhook({
            URL_ENV: "https://hooks.example.com/SECRETTOKEN",
            EVENTS_ENV: "setup_admitted"})
        self.assertEqual(line["status"], "PASS")
        self.assertIn("hooks.example.com", line["detail"])
        self.assertIn("setup_admitted", line["detail"])
        self.assertIn("disabled: cycle_withheld, cycle_recovered",
                      line["detail"])
        self.assertNotIn("SECRETTOKEN", line["detail"])

    def test_all_events_via_env(self):
        line = doctor_cli.check_webhook({
            URL_ENV: "https://hooks.example.com/hook",
            EVENTS_ENV: "cycle_recovered,setup_admitted,"
                        "cycle_withheld"})
        self.assertEqual(line["status"], "PASS")
        self.assertIn("(all events)", line["detail"])

    def test_invalid_events_warn_in_every_url_state(self):
        for env in ({EVENTS_ENV: "bogusSECRET"},
                    {URL_ENV: "https://hooks.example.com/SECRET",
                     EVENTS_ENV: "setup_admitted,setup_admitted"},
                    {URL_ENV: "file:///etc/passwd",
                     EVENTS_ENV: ""}):
            line = doctor_cli.check_webhook(env)
            if env.get(EVENTS_ENV):
                self.assertEqual(line["status"], "WARN", env)
                self.assertIn("every webhook event stays off",
                              line["detail"])
            self.assertNotIn("bogusSECRET", line["detail"])
            self.assertNotIn("SECRET", line["detail"].replace(
                "SECRETTOKEN", ""))

    def test_precedence_caveat_names_both_flags_everywhere(self):
        cases = ({},
                 {URL_ENV: "https://hooks.example.com/hook"},
                 {URL_ENV: "https://hooks.example.com/hook",
                  EVENTS_ENV: "setup_admitted"},
                 {EVENTS_ENV: "bogus"},
                 {URL_ENV: "https://user:pw@hooks.example.com/x"})
        for env in cases:
            detail = doctor_cli.check_webhook(env)["detail"]
            self.assertIn("--webhook-url", detail, env)
            self.assertIn("--webhook-events", detail, env)
            self.assertNotIn("pw@", detail)

    def test_doctor_never_sends(self):
        src = (ROOT / "doctor_cli.py").read_text(encoding="utf-8")
        self.assertNotIn("run_webhook_test", src)
        self.assertNotIn("_deliver", src)


class DocsTests(unittest.TestCase):
    def test_docs_cover_toggles_test_ping_and_outcomes(self):
        docs = (ROOT / "DOCS.html").read_text(encoding="utf-8")
        for needle in ("--webhook-events", EVENTS_ENV,
                       "--webhook-test", "webhook_test",
                       "outcome=delivered", "outcome=skipped",
                       "outcome=failed"):
            self.assertIn(needle, docs)
        # Root README is repo-only (does not ship in the slim zip).
        readme_path = ROOT.parent / "README.md"
        if readme_path.is_file():
            readme = readme_path.read_text(encoding="utf-8")
            self.assertIn("--webhook-events", readme)
            self.assertIn("--webhook-test", readme)


if __name__ == "__main__":
    unittest.main()
