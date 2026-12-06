"""v2.5.147 Bundle B — per-instance MT5 terminal selection.

The FE4 Phase 0 recipe (v2.5.146) stopped at a missing knob: every
entry point connected through a bare mt5.initialize(), so all
instances on a machine shared the one running terminal and its
account. This bundle adds OPTIONAL selection, plumbed through the
codebase's single initialize() call site (MT5Feed.connect), so
every MT5Feed construction inherits it:

- MT5Feed(terminal=..., login=...) passes exactly the provided
  arguments to mt5.initialize (path= / login=); with neither, the
  call is the bare mt5.initialize() of every prior release;
- no password is accepted, stored or logged anywhere;
- an asserted login is verified against account_info().login at
  the point connect() already reads the account record: a
  mismatch fails the connect closed — one initialize attempt, a
  clear message, terminal shut down, the usual backoff — and the
  scanner's start path turns a failed connect into a startup
  refusal, so no scan ever proceeds on the wrong account;
- the scanner exposes --terminal / --login (CLI + config dict
  only; deliberately no environment-variable defaults — see
  scanner.parse_args), plumbed through DEFAULT_CONFIG /
  __main__ into the feed.

Feed behaviour is tested against the established MT5 stub pattern
(mt5_feed loaded standalone with a fake MetaTrader5 module, as in
test_v25139_bundle_c); CLI parsing is tested through the same
standalone-exec parse_args harness as test_v2516.
"""
import ast
import argparse
import contextlib
import importlib.util
import io
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

# Imported for residence, not direct use: _feed_module() execs
# mt5_feed under patch.dict(sys.modules), which restores
# sys.modules on exit — if numpy/pandas were first imported
# inside that exec, they would be evicted and the next exec
# would try to reload numpy's C extensions ("cannot load module
# more than once per process"). Having them resident first
# keeps every exec's imports as plain sys.modules lookups.
import numpy  # noqa: F401
import pandas  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
TMP = Path("/home/hatch/workspace/.tmp-v25147b")
TMP.mkdir(parents=True, exist_ok=True)

ACCOUNT_LOGIN = 424242
TERMINAL_PATH = r"C:\MT5-XAGUSD\terminal64.exe"


def _feed_module(account_login=ACCOUNT_LOGIN):
    """mt5_feed loaded against a recording MetaTrader5 stub."""
    stub = SimpleNamespace(**{f'TIMEFRAME_{tf}': i for i, tf in enumerate(
        ('M1', 'M5', 'M15', 'M30', 'H1', 'H4', 'D1', 'W1'))})
    calls = {"initialize": [], "shutdown": 0, "symbol_select": 0}
    stub.initialize = lambda *a, **k: calls["initialize"].append((a, k)) or True
    stub.last_error = lambda: (1, "no terminal")
    stub.shutdown = lambda: calls.__setitem__("shutdown", calls["shutdown"] + 1)
    stub.terminal_info = lambda: SimpleNamespace(
        connected=True, company="Broker", build=1)
    stub.account_info = lambda: SimpleNamespace(login=account_login)
    stub.symbol_select = lambda *a: calls.__setitem__(
        "symbol_select", calls["symbol_select"] + 1) or True
    stub.symbol_info_tick = lambda sym: SimpleNamespace(
        bid=100., ask=100.2, time=1700000000)
    spec = importlib.util.spec_from_file_location(
        '_v25147_test_feed', ROOT / 'mt5_feed.py')
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {'MetaTrader5': stub}):
        spec.loader.exec_module(module)
    return module, stub, calls


def _connect(feed, module):
    """connect() with sleeps neutralised; returns (ok, stdout)."""
    out = io.StringIO()
    with patch.object(module.time, "sleep", lambda *_: None), \
         contextlib.redirect_stdout(out):
        ok = feed.connect()
    return ok, out.getvalue()


class InitializePlumbingTests(unittest.TestCase):
    def test_default_connect_calls_bare_initialize(self):
        module, stub, calls = _feed_module()
        feed = module.MT5Feed("XAUUSD")
        ok, _ = _connect(feed, module)
        self.assertTrue(ok)
        # The historical call, byte-for-byte: no args, no kwargs.
        self.assertEqual(calls["initialize"], [((), {})])

    def test_terminal_only_passes_path_kwarg_only(self):
        module, stub, calls = _feed_module()
        feed = module.MT5Feed("XAGUSD", terminal=TERMINAL_PATH)
        ok, _ = _connect(feed, module)
        self.assertTrue(ok)
        self.assertEqual(calls["initialize"],
                         [((), {"path": TERMINAL_PATH})])

    def test_login_only_passes_login_kwarg_only(self):
        module, stub, calls = _feed_module()
        feed = module.MT5Feed("XAUUSD", login=ACCOUNT_LOGIN)
        ok, _ = _connect(feed, module)
        self.assertTrue(ok)
        self.assertEqual(calls["initialize"],
                         [((), {"login": ACCOUNT_LOGIN})])

    def test_both_pass_both_kwargs_and_never_a_password(self):
        module, stub, calls = _feed_module()
        feed = module.MT5Feed("XAGUSD", terminal=TERMINAL_PATH,
                              login=ACCOUNT_LOGIN)
        ok, _ = _connect(feed, module)
        self.assertTrue(ok)
        self.assertEqual(calls["initialize"], [((), {
            "path": TERMINAL_PATH, "login": ACCOUNT_LOGIN})])
        for _, kwargs in calls["initialize"]:
            self.assertNotIn("password", kwargs)


class LoginAssertionTests(unittest.TestCase):
    def test_matching_login_connects(self):
        module, stub, calls = _feed_module(account_login=ACCOUNT_LOGIN)
        feed = module.MT5Feed("XAUUSD", login=ACCOUNT_LOGIN)
        ok, _ = _connect(feed, module)
        self.assertTrue(ok)
        self.assertTrue(feed._connected)

    def test_mismatch_fails_closed_after_one_attempt(self):
        module, stub, calls = _feed_module(account_login=999999)
        feed = module.MT5Feed("XAUUSD", retries=5, login=ACCOUNT_LOGIN)
        ok, out = _connect(feed, module)
        self.assertFalse(ok)
        # Deterministic error: the remaining retries are NOT burned.
        self.assertEqual(len(calls["initialize"]), 1)
        # The terminal session is shut back down, nothing is left
        # connected, and symbol resolution (the first scan step)
        # is never reached — no scan can proceed.
        self.assertEqual(calls["shutdown"], 1)
        self.assertFalse(feed._connected)
        self.assertEqual(calls["symbol_select"], 0)
        # A clear message, and the usual reconnect backoff applies.
        self.assertIn("Account mismatch", out)
        self.assertIn("Refusing to scan on the wrong account", out)
        self.assertGreater(feed._backoff_until, 0.0)
        # Privacy rule: neither login value is printed.
        self.assertNotIn(str(ACCOUNT_LOGIN), out)
        self.assertNotIn("999999", out)

    def test_malformed_account_login_fails_closed(self):
        for bad in ("424242", True, None, 42.5):
            module, stub, calls = _feed_module(account_login=bad)
            feed = module.MT5Feed("XAUUSD", login=ACCOUNT_LOGIN)
            ok, out = _connect(feed, module)
            self.assertFalse(ok, f"account login {bad!r} must not pass")
            self.assertIn("Account mismatch", out)

    def test_no_assertion_means_no_verification(self):
        # Without --login, any account the terminal holds is the
        # account — the pre-v2.5.147 behaviour, unchanged.
        module, stub, calls = _feed_module(account_login=999999)
        feed = module.MT5Feed("XAUUSD")
        ok, _ = _connect(feed, module)
        self.assertTrue(ok)


class SelectionValidationTests(unittest.TestCase):
    def test_login_must_be_a_positive_integer(self):
        module, _, _ = _feed_module()
        for bad in (0, -7, True, "424242", 42.5):
            with self.assertRaises(ValueError, msg=f"login={bad!r}"):
                module.MT5Feed("XAUUSD", login=bad)

    def test_terminal_must_be_a_nonempty_string(self):
        module, _, _ = _feed_module()
        for bad in ("", "   ", 123, b"C:\\MT5"):
            with self.assertRaises(ValueError, msg=f"terminal={bad!r}"):
                module.MT5Feed("XAUUSD", terminal=bad)

    def test_selection_is_stored_normalised(self):
        module, _, _ = _feed_module()
        feed = module.MT5Feed("XAUUSD", terminal="  " + TERMINAL_PATH + " ",
                              login=ACCOUNT_LOGIN)
        self.assertEqual(feed.terminal_path, TERMINAL_PATH)
        self.assertEqual(feed.expected_login, ACCOUNT_LOGIN)
        bare = module.MT5Feed("XAUUSD")
        self.assertIsNone(bare.terminal_path)
        self.assertIsNone(bare.expected_login)


def _parse_args():
    """scanner.parse_args exec'd standalone (the test_v2516 harness)."""
    source = ROOT / 'scanner.py'
    node = next(n for n in ast.parse(source.read_text()).body
                if isinstance(n, ast.FunctionDef) and n.name == 'parse_args')
    scope = {'argparse': argparse}
    exec(compile(ast.fix_missing_locations(
        ast.Module(body=[node], type_ignores=[])), str(source), 'exec'), scope)
    return scope['parse_args']


class ScannerCliTests(unittest.TestCase):
    def test_flags_parse_and_default_to_none(self):
        parse_args = _parse_args()
        with patch.object(sys, 'argv', ['scanner.py']):
            args = parse_args()
        self.assertIsNone(args.terminal)
        self.assertIsNone(args.login)
        with patch.object(sys, 'argv', [
                'scanner.py', '--terminal', TERMINAL_PATH,
                '--login', str(ACCOUNT_LOGIN)]):
            args = parse_args()
        self.assertEqual(args.terminal, TERMINAL_PATH)
        self.assertEqual(args.login, ACCOUNT_LOGIN)
        self.assertIsInstance(args.login, int)

    def test_parsers_do_not_leak_state_between_instances(self):
        # Two instances configured back to back (the multi-instance
        # recipe's shape): each parse sees only its own argv.
        parse_args = _parse_args()
        with patch.object(sys, 'argv', [
                'scanner.py', '--symbol', 'XAGUSD',
                '--terminal', TERMINAL_PATH, '--login', '111']):
            first = parse_args()
        with patch.object(sys, 'argv', ['scanner.py', '--symbol', 'XAUUSD']):
            second = parse_args()
        self.assertEqual((first.terminal, first.login),
                         (TERMINAL_PATH, 111))
        self.assertEqual((second.terminal, second.login), (None, None))

    def test_config_plumbing_pins(self):
        scanner = (ROOT / "scanner.py").read_text(encoding="utf-8")
        # DEFAULT_CONFIG carries the selection, off by default.
        self.assertIn('"mt5_terminal_path": None,', scanner)
        self.assertIn('"mt5_login":         None,', scanner)
        # The feed construction receives it from the config.
        self.assertIn('terminal=self.cfg["mt5_terminal_path"],', scanner)
        self.assertIn('login=self.cfg["mt5_login"],', scanner)
        # __main__ maps the CLI flags into the config.
        self.assertIn('"mt5_terminal_path": args.terminal,', scanner)
        self.assertIn('"mt5_login":         args.login,', scanner)

    def test_startup_refusal_pin(self):
        # The fail-closed chain's last link already exists and is
        # pinned here so it cannot quietly soften: a failed
        # connect() at startup raises before any scanning.
        scanner = (ROOT / "scanner.py").read_text(encoding="utf-8")
        self.assertIn("if not self.feed.connect():", scanner)
        self.assertIn('raise RuntimeError("Could not connect to MT5; '
                      'check terminal/account before restarting")', scanner)

    def test_no_password_surface_anywhere(self):
        # No --password flag, no password config key, and the feed
        # never builds a password kwarg.
        scanner = (ROOT / "scanner.py").read_text(encoding="utf-8")
        feed = (ROOT / "mt5_feed.py").read_text(encoding="utf-8")
        self.assertNotIn("--password", scanner)
        self.assertNotIn('"password"', scanner)
        self.assertNotIn('"password"', feed)
        self.assertNotIn('kwargs["password"]', feed)


if __name__ == "__main__":
    unittest.main()
