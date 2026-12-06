"""
mt5_feed.py — Robust MT5 data feed with auto-reconnect.
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timezone, timedelta
from numbers import Integral
from runtime_identity import account_fingerprint
from broker_spec import normalize_symbol_spec, broker_number, FLOAT_FIELDS, INTEGER_FIELDS
from research_geometry import midpoint
from research_statistics import finite_number
from numbers import Real
import time
import math
import random
import traceback
from app_paths import _note_cleanup_failure


def broker_tick_time(tick):
    seconds = tick.time
    if isinstance(seconds, bool) or not isinstance(seconds, Integral) or seconds <= 0:
        raise ValueError("Broker tick seconds must be a positive integer")
    milliseconds = getattr(tick, "time_msc", None)
    if milliseconds is None:
        return datetime.fromtimestamp(int(seconds), timezone.utc)
    if (
        isinstance(milliseconds, bool) or not isinstance(milliseconds, Integral)
        or milliseconds <= 0 or milliseconds // 1000 != seconds
    ):
        raise ValueError("Broker tick milliseconds are invalid or inconsistent")
    return datetime.fromtimestamp(int(seconds), timezone.utc) + timedelta(
        milliseconds=int(milliseconds % 1000)
    )


def valid_broker_tick(tick) -> bool:
    """One validation boundary for symbol resolution and live quotes."""
    try:
        # The native SDK must not project non-native/complex/container values
        # into executable prices before downstream validators can inspect them.
        bid, ask = broker_number(tick.bid, "bid"), broker_number(tick.ask, "ask")
        if not all(math.isfinite(x) for x in (bid, ask)):
            return False
        if bid <= 0 or ask < bid:
            return False
        broker_tick_time(tick)
    except (AttributeError, TypeError, ValueError, OverflowError, OSError):
        return False
    return True


TIMEFRAME_MAP = {
    "M1":  mt5.TIMEFRAME_M1,
    "M5":  mt5.TIMEFRAME_M5,
    "M15": mt5.TIMEFRAME_M15,
    "M30": mt5.TIMEFRAME_M30,
    "H1":  mt5.TIMEFRAME_H1,
    "H4":  mt5.TIMEFRAME_H4,
    "D1":  mt5.TIMEFRAME_D1,
    "W1":  mt5.TIMEFRAME_W1,
}

# Alternative symbol names brokers use for gold
XAUUSD_ALIASES = [
    "XAUUSD", "XAUUSDm", "GOLD", "GOLDm",
    "XAUUSD.", "XAUUSD+", "XAU/USD",
]


class MT5Feed:
    # v2.5.139 (T8): bounded exponential backoff between connect()
    # calls. A dead terminal used to be retried on every tick — each
    # ensure_connected() ran a full burst of attempts with fixed 2 s
    # sleeps, indefinitely, logging every attempt. Now a failed
    # connect() starts a cooldown that doubles per consecutive failure
    # (2 s base, 60 s cap, ±20% jitter); connect() during the cooldown
    # returns False immediately, one log line is printed per backoff
    # step, and a successful connect resets the schedule.
    BACKOFF_BASE_SECONDS = 2.0
    BACKOFF_MAX_SECONDS = 60.0

    def __init__(self, symbol: str = "XAUUSD", retries: int = 5, *,
                 terminal: str | None = None, login: int | None = None):
        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("Symbol must be a nonempty string")
        if isinstance(retries, (bool, np.bool_)) or not isinstance(retries, Integral) or retries <= 0:
            raise ValueError("Retries must be a positive integer")
        # v2.5.147 (Bundle B): optional per-instance terminal/account
        # selection, for multi-instance runs (DOCS, "Running more
        # than one symbol"). Both default to None, which keeps the
        # historical behaviour — attach to the already-running
        # terminal and its logged-in account via the bare
        # mt5.initialize() call. No password is accepted, stored or
        # logged anywhere: selection relies on the chosen terminal
        # already holding a session for the account, and `login`
        # acts as an assertion verified after init (see connect()).
        if terminal is not None and (
            not isinstance(terminal, str) or not terminal.strip()
        ):
            raise ValueError("Terminal path must be a nonempty string")
        if login is not None and (
            isinstance(login, (bool, np.bool_))
            or not isinstance(login, Integral) or login <= 0
        ):
            raise ValueError("Login must be a positive integer")
        self.symbol      = symbol.strip()
        self.retries     = int(retries)
        self.terminal_path  = terminal.strip() if terminal is not None else None
        self.expected_login = int(login) if login is not None else None
        self._initialized = False
        self._connected  = False
        self._symbol_ok  = False
        self._backoff_delay = self.BACKOFF_BASE_SECONDS
        self._backoff_until = 0.0

    def _initialize(self) -> bool:
        """Call mt5.initialize() with exactly the configured selection.

        With no terminal/login configured this is the bare
        mt5.initialize() of every release up to v2.5.146 — no
        arguments at all. Otherwise only the provided arguments are
        passed (path and/or login); a password is never passed.
        """
        kwargs = {}
        if self.terminal_path is not None:
            kwargs["path"] = self.terminal_path
        if self.expected_login is not None:
            kwargs["login"] = self.expected_login
        if not kwargs:
            return mt5.initialize()
        return mt5.initialize(**kwargs)

    def _login_matches(self, acct) -> bool:
        """True when the connected account is the asserted login.

        Fails closed: a missing or malformed login on the account
        record counts as a mismatch, never as a pass.
        """
        actual = getattr(acct, "login", None)
        if isinstance(actual, (bool, np.bool_)) or not isinstance(actual, Integral):
            return False
        return int(actual) == self.expected_login

    # ── Connection ───────────────────────────────────────────
    def connect(self) -> bool:
        if time.monotonic() < self._backoff_until:
            return False  # reconnect cooldown; the step was logged when set
        # A failed native shutdown leaves ownership uncertain. Retry cleanup
        # before any new initialization; never reuse old readiness flags.
        if self._initialized:
            self.disconnect()
        self._connected = False
        self._symbol_ok = False
        login_mismatch = False
        try:
            for attempt in range(1, self.retries + 1):
                if not self._initialize():
                    err = mt5.last_error()
                    print(f"[MT5] Init attempt {attempt}/{self.retries} failed: {err}")
                    time.sleep(2)
                    continue

                self._initialized = True
                info = mt5.terminal_info()
                acct = mt5.account_info()
                if info is None or getattr(info, "connected", False) is not True or acct is None:
                    print("[MT5] Terminal initialized but broker connection/account unavailable")
                    self.disconnect()
                    time.sleep(2)
                    continue

                if self.expected_login is not None and not self._login_matches(acct):
                    # v2.5.147 (Bundle B): the asserted --login is
                    # verified against the account the terminal is
                    # actually connected to, at the one place the
                    # account record is already read. A mismatch is
                    # a deterministic configuration error, not a
                    # transient failure: stop here instead of burning
                    # the remaining attempts, and fail this connect()
                    # (the backoff tail below still applies, so a
                    # caller that retries does so on the cooldown
                    # schedule — and succeeds if the terminal is
                    # meanwhile logged into the asserted account).
                    # Neither login value is printed, per the
                    # account-privacy rule in the block below.
                    print("[MT5] Account mismatch: the connected terminal is "
                          "logged in to a different account than the one "
                          "asserted by --login. Refusing to scan on the "
                          "wrong account.")
                    self.disconnect()
                    login_mismatch = True
                    break

                if info:
                    print(f"[MT5] Terminal: {info.company}  Build {info.build}")
                if acct:
                    # Never print account-identifying values (login,
                    # server, balance): logs are captured and shared for
                    # research support. Connection status only — the
                    # account is identified elsewhere by its SHA-256
                    # fingerprint (runtime_identity.account_fingerprint).
                    print("[MT5] Account : connected (identity fingerprinted, not printed)")

                self._connected = True

                # Try to select the symbol — try aliases if needed
                resolved = self._resolve_symbol()
                if resolved:
                    self.symbol    = resolved
                    self._symbol_ok = True
                    print(f"[MT5] Symbol   : {self.symbol} — ready")
                else:
                    # Symbol not found yet — proceed anyway, will retry each tick
                    self._symbol_ok = False
                    print(f"[MT5] WARNING  : {self.symbol} not found in Market Watch yet")
                    print("[MT5] FIX      : In MT5 → Market Watch → right-click → Show All → find XAUUSD")
                    print("[MT5] Scanning will start as soon as the symbol becomes available")

                self._backoff_delay = self.BACKOFF_BASE_SECONDS
                self._backoff_until = 0.0
                return True  # Connected to terminal — symbol retry happens in loop

        except BaseException as primary:
            try:
                self.disconnect()
            except BaseException as secondary:
                _note_cleanup_failure(primary, secondary, context='MT5 initialization cleanup')
                try:
                    traceback.print_exc()
                except BaseException as diagnostic:
                    _note_cleanup_failure(primary, diagnostic, context='MT5 cleanup traceback')
            raise

        delay = self._backoff_delay
        wait = delay * random.uniform(0.8, 1.2)
        self._backoff_until = time.monotonic() + wait
        self._backoff_delay = min(self.BACKOFF_MAX_SECONDS, delay * 2)
        if login_mismatch:
            print(f"[MT5] Startup refused on account mismatch; "
                  f"reconnect backoff {wait:.0f}s (next step {self._backoff_delay:.0f}s)")
        else:
            print(f"[MT5] Could not connect after {self.retries} attempts; "
                  f"reconnect backoff {wait:.0f}s (next step {self._backoff_delay:.0f}s)")
        return False

    def _resolve_symbol(self) -> str | None:
        """Try the configured symbol then common aliases. Return the working name."""
        # Gold aliases are a gold-family convenience, never an asset fallback.
        candidates = [self.symbol]
        if self.symbol in XAUUSD_ALIASES:
            candidates += [a for a in XAUUSD_ALIASES if a != self.symbol]
        for sym in candidates:
            # First try selecting it
            if mt5.symbol_select(sym, True):
                time.sleep(0.1)
                # Verify we can actually get a tick
                tick = mt5.symbol_info_tick(sym)
                if valid_broker_tick(tick):
                    return sym
            # Try without selecting (it may already be visible)
            tick = mt5.symbol_info_tick(sym)
            if valid_broker_tick(tick):
                mt5.symbol_select(sym, True)
                return sym
        return None

    def ensure_symbol(self) -> bool:
        """Re-attempt symbol resolution if not yet available."""
        if self._symbol_ok:
            return True
        resolved = self._resolve_symbol()
        if resolved:
            self.symbol     = resolved
            self._symbol_ok = True
            print(f"[MT5] Symbol now available: {self.symbol}")
        return self._symbol_ok

    def disconnect(self):
        # Readiness is invalidated even when native shutdown raises. Preserve
        # session ownership on failure so a subsequent call can retry cleanup.
        owned = self._initialized or self._connected
        self._connected = False
        self._symbol_ok = False
        if owned:
            self._initialized = True
            mt5.shutdown()
            self._initialized = False

    def ensure_connected(self) -> bool:
        if not self._connected:
            return self.connect()
        try:
            terminal = mt5.terminal_info()
        except BaseException:
            self._connected = False
            self._symbol_ok = False
            raise
        if terminal is None or getattr(terminal, "connected", False) is not True:
            print("[MT5] Lost connection — reconnecting...")
            self._connected = False
            self._symbol_ok = False
            return self.connect()
        return True

    # ── Data methods ─────────────────────────────────────────
    def get_tick(self) -> dict:
        if not self.ensure_connected():
            return {}
        # If symbol not ready, try to resolve it now
        if not self.ensure_symbol():
            return {}
        tick = mt5.symbol_info_tick(self.symbol)
        if not valid_broker_tick(tick):
            # Symbol may have disappeared from market watch — re-select
            self._symbol_ok = False
            return {}
        bid, ask = float(tick.bid), float(tick.ask)
        return {
            # Preserve broker precision.  Rounding every symbol to two
            # decimals can erase a valid spread on 3-digit gold symbols.
            "bid": bid,
            "ask": ask,
            "mid": midpoint(bid, ask),
            "spread": ask - bid,
            "time": broker_tick_time(tick),
            "time_msc": int(getattr(tick, "time_msc", None) or tick.time * 1000),
            "symbol": self.symbol,
        }

    def get_ohlcv(
        self, tf: str, bars: int = 500, closed_only: bool = True
    ) -> pd.DataFrame | None:
        if not isinstance(tf, str) or tf not in TIMEFRAME_MAP:
            raise ValueError("Unsupported timeframe")
        if isinstance(bars, (bool, np.bool_)) or not isinstance(bars, Integral) or bars <= 0:
            raise ValueError("Bar count must be a positive integer")
        if not isinstance(closed_only, bool):
            raise ValueError("closed_only must be a boolean")
        timeframe = TIMEFRAME_MAP[tf]
        bars = int(bars)
        if not self.ensure_connected() or not self.ensure_symbol():
            return None
        # MT5 position 0 is the currently-forming candle.  Strategy decisions
        # use closed candles by default to match the historical engine.
        start_pos = 1 if closed_only else 0
        rates = mt5.copy_rates_from_pos(
            self.symbol, timeframe, start_pos, bars
        )
        if rates is None or len(rates) == 0:
            # One retry with re-select
            mt5.symbol_select(self.symbol, True)
            time.sleep(0.3)
            rates = mt5.copy_rates_from_pos(
                self.symbol, timeframe, start_pos, bars
            )
            if rates is None or len(rates) == 0:
                return None
        df = pd.DataFrame(rates)
        # MetaTrader timestamps are UTC.  Keep the timezone explicit so
        # snapshots, session gates and news windows cannot inherit host time.
        df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
        df.set_index("time", inplace=True)
        df.rename(columns={
            "open":        "Open",
            "high":        "High",
            "low":         "Low",
            "close":       "Close",
            "tick_volume": "Volume",
        }, inplace=True)
        return df[["Open", "High", "Low", "Close", "Volume"]]

    def get_account(self) -> dict:
        if not self.ensure_connected():
            return {}
        acc = mt5.account_info()
        if acc is None:
            return {}
        try:
            identity = account_fingerprint({
                "login": acc.login, "server": acc.server,
                "company": acc.company, "currency": acc.currency,
            })
            native = {
                "balance": acc.balance, "equity": acc.equity,
                "margin": acc.margin, "free_margin": acc.margin_free,
                "profit": acc.profit,
            }
            # Preserve the native SDK type boundary before float projection.
            # Unlike symbol constraints/prices, account values may be negative.
            if any(not isinstance(value, Real) for value in native.values()):
                return {}
            financial = {key: finite_number(value, "Broker " + key)
                         for key, value in native.items()}
            # Zero/negative finite equity can be a genuine account state.
            # The paper-risk boundary, not the market-data reader, blocks sizing.
            if not all(math.isfinite(value) for value in financial.values()):
                return {}
        except (AttributeError, ValueError, TypeError, OverflowError):
            return {}
        return {
            **financial,
            "leverage":    acc.leverage,
            "currency":    acc.currency,
            "server":      acc.server,
            "broker":      acc.company,
            "account_identity_sha256": identity,
        }

    def get_source_identity(self) -> dict:
        """Return non-secret broker/feed identity for portable artifacts."""
        if not self.ensure_connected():
            return {}
        terminal = mt5.terminal_info()
        account = mt5.account_info()
        return {
            "provider": "MetaTrader 5",
            "broker": getattr(terminal, "company", None),
            "server": getattr(account, "server", None),
            "terminal_build": getattr(terminal, "build", None),
            "symbol": self.symbol,
        }

    def get_symbol_spec(self) -> dict:
        """Return broker-native sizing fields; no trading operation is performed."""
        if not self.ensure_connected() or not self.ensure_symbol():
            return {}
        info = mt5.symbol_info(self.symbol)
        if info is None:
            return {}
        raw = {field: getattr(info, field, None) for field in FLOAT_FIELDS + INTEGER_FIELDS}
        raw["symbol"] = self.symbol
        # Return no sizing authority on malformed fields, without rounding,
        # coercing booleans to 1 or truncating fractional broker constraints.
        try:
            return normalize_symbol_spec(raw, require_native_fields=True)
        except (ValueError, TypeError, OverflowError) as exc:
            print(f"[MT5] Invalid symbol specification for {self.symbol}: {exc}")
            return {}

    def get_ticks_range(self, date_from, date_to) -> pd.DataFrame | None:
        """Return UTC-indexed executable bid/ask ticks for research replay."""
        if isinstance(date_from, (bool, np.bool_)) or isinstance(date_to, (bool, np.bool_)):
            raise ValueError("Tick range timestamps cannot be boolean")
        start = pd.Timestamp(date_from)
        end = pd.Timestamp(date_to)
        if pd.isna(start) or pd.isna(end):
            raise ValueError("Tick range timestamps cannot be missing")
        if start.tzinfo is None or end.tzinfo is None:
            raise ValueError("Tick range timestamps must be timezone-aware")
        if end <= start:
            raise ValueError("Tick range end must be after start")
        if not self.ensure_connected() or not self.ensure_symbol():
            return None
        values = mt5.copy_ticks_range(
            self.symbol,
            start.tz_convert("UTC").to_pydatetime(),
            end.tz_convert("UTC").to_pydatetime(),
            mt5.COPY_TICKS_ALL,
        )
        if values is None:
            print(f"[MT5] Tick history error: {mt5.last_error()}")
            return None
        frame = pd.DataFrame(values)
        if frame.empty:
            return frame
        if "time_msc" in frame:
            frame["time"] = pd.to_datetime(
                frame["time_msc"], unit="ms", utc=True
            )
        else:
            frame["time"] = pd.to_datetime(
                frame["time"], unit="s", utc=True
            )
        frame = frame.set_index("time").sort_index(kind="stable")
        columns = [
            name for name in (
                "bid", "ask", "last", "volume", "time_msc",
                "flags", "volume_real",
            )
            if name in frame.columns
        ]
        return frame[columns]
