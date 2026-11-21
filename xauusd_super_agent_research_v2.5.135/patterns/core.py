"""
patterns.py — XAUUSD Complete Analysis Engine (Upgraded)
All strategies from xauusd_terminal.py — zero AI, zero API required.
Covers: Candlesticks · Chart Patterns · SMC/ICT · Bill Williams ·
        Indicators · Volume Intelligence · Market Session · Gold-specific rules
"""

__all__ = ['Decimal', 'Direction', 'Enum', 'PKT', 'Pattern', 'PatternType', 'Real', 'UTC', '_asian_session', '_atr', '_bar_time_utc', '_decision_time_utc', '_is_current_retest', '_make', '_ts', '_utc_session', 'adx_components', 'argrelextrema', 'asian_bars', 'dataclass', 'datetime', 'ema_series', 'field', 'finite_mean', 'localcontext', 'math', 'midpoint', 'money_flow_index', 'nested_failure', 'np', 'pd', 'real_number', 'rsi_from_averages', 'session_bars', 'signed_ema_series', 'timedelta', 'timezone', 'valid_pattern_geometry', 'warn_rate_limited', 'weighted_price_mean']

from indicator_math import ema_series, signed_ema_series

import numpy as np
from indicator_math import rsi_from_averages, adx_components, money_flow_index
from research_geometry import midpoint, real_number, weighted_price_mean
from decimal import Decimal, localcontext
from research_statistics import finite_mean
import pandas as pd
import math
from operational_log import warn_rate_limited
from detector_health import nested_failure
from session_clock import decision_time as _decision_time_utc, session_bars, asian_bars
try:
    from scipy.signal import argrelextrema
except ImportError:
    def argrelextrema(values, comparator, order=1):
        """Small NumPy fallback used when SciPy is unavailable."""
        arr = np.asarray(values)
        matches = []
        for i in range(order, len(arr) - order):
            centre = arr[i]
            neighbours = np.concatenate(
                (arr[i-order:i], arr[i+1:i+order+1])
            )
            if np.all(comparator(centre, neighbours)):
                matches.append(i)
        return (np.asarray(matches, dtype=int),)
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from enum import Enum
from numbers import Real


class Direction(Enum):
    BULLISH = "BULLISH"
    BEARISH = "BEARISH"
    NEUTRAL = "NEUTRAL"


class PatternType(Enum):
    CHART        = "CHART"
    CANDLE       = "CANDLE"
    SR           = "SR"
    INDICATOR    = "INDICATOR"
    VOLUME       = "VOLUME"
    SMC          = "SMC"
    BILLWILLIAMS = "BILLWILLIAMS"
    SESSION      = "SESSION"
    GOLD         = "GOLD"
    KILLZONE     = "KILLZONE"
    HTF_BIAS     = "HTF_BIAS"
    FIBONACCI    = "FIBONACCI"
    PROBABILITY  = "PROBABILITY"


@dataclass
class Pattern:
    name:        str
    ptype:       PatternType
    direction:   Direction
    confidence:  float
    timeframe:   str
    timestamp:   datetime
    entry:       float
    stop_loss:   float
    take_profit: float
    notes:       str = ""
    key_levels:  list = field(default_factory=list)

    @property
    def rr(self) -> float:
        if self.direction == Direction.BULLISH and not (
            self.stop_loss < self.entry < self.take_profit
        ):
            return 0.0
        if self.direction == Direction.BEARISH and not (
            self.take_profit < self.entry < self.stop_loss
        ):
            return 0.0
        if self.direction == Direction.NEUTRAL:
            return 0.0
        risk   = abs(self.entry - self.stop_loss)
        reward = abs(self.entry - self.take_profit)
        return round(reward / risk, 1) if risk > 0 else 0.0

    @property
    def signal(self) -> str:
        if self.direction == Direction.BULLISH: return "BUY"
        if self.direction == Direction.BEARISH: return "SELL"
        return "WATCH"



def valid_pattern_geometry(pattern) -> bool:
    """Reject impossible/non-finite detector output before scoring or display."""
    try:
        if pattern.direction not in (Direction.BULLISH, Direction.BEARISH, Direction.NEUTRAL):
            return False
        raw = (pattern.entry, pattern.stop_loss, pattern.take_profit, pattern.confidence)
        # Raw detector outputs must already be real scalar arithmetic values.
        # The scoring snapshot separately supports normalized numeric text.
        if any(isinstance(value, (bool, np.bool_)) or not isinstance(value, Real) for value in raw):
            return False
        entry, stop, target, confidence = map(float, raw)
        if not all(math.isfinite(value) for value in (entry, stop, target, confidence)) or min(entry, stop, target) <= 0 or not 0 <= confidence <= 100:
            return False
        if pattern.direction == Direction.BULLISH:
            return stop < entry < target and math.isfinite((target-entry)/(entry-stop))
        if pattern.direction == Direction.BEARISH:
            return target < entry < stop and math.isfinite((entry-target)/(stop-entry))
        return True  # Context remains WATCH, never a trade admission.
    except (AttributeError, TypeError, ValueError, OverflowError):
        return False


UTC = timezone.utc
PKT = timezone(timedelta(hours=5), "PKT")


def _atr(df, period=14):
    h, l, c = df["High"], df["Low"], df["Close"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    v  = tr.rolling(period).mean().iloc[-1]
    if math.isfinite(float(v)):return float(v)
    # A mature rolling mean can overflow internally even when the mean is
    # representable. Recover the actual TR window, not an infinite range sum.
    return finite_mean(tr.iloc[-period:]) if len(tr)>=period else finite_mean(h-l)


def _ts(df):
    t = df.index[-1]
    return t.to_pydatetime() if hasattr(t, "to_pydatetime") else datetime.now()


def _bar_time_utc(df):
    """Return the last bar timestamp in UTC, never the host wall clock."""
    if not isinstance(df.index, pd.DatetimeIndex) or len(df.index) == 0:
        return None
    value = pd.Timestamp(df.index[-1])
    if value.tzinfo is None:
        value = value.tz_localize("UTC")
    else:
        value = value.tz_convert("UTC")
    return value.to_pydatetime()


def _utc_session(df, start: datetime, end: datetime, tf=None):
    """Only nominally closed candles fully contained within this UTC range."""
    return session_bars(df, tf, start, end)


def _asian_session(df, moment: datetime, tf=None):
    """Asian night associated with decision time, excluding unavailable OHLC."""
    return asian_bars(df, tf, moment)


def _is_current_retest(cur: float, level: float, atr: float, direction: Direction) -> bool:
    """True only while the latest close is genuinely testing the level."""
    tolerance = max(0.35, min(float(atr) * 0.50, 3.0))
    if abs(float(cur) - float(level)) > tolerance:
        return False
    if direction == Direction.BULLISH:
        return cur >= level - tolerance * 0.15
    if direction == Direction.BEARISH:
        return cur <= level + tolerance * 0.15
    return False


def _make(cur, a, direction, conf, tf, ts, ptype, name, notes="",
          sl_mult=1.5, tp_mult=3.0, levels=None):
    if direction == Direction.BULLISH:
        sl, tp = cur - sl_mult * a, cur + tp_mult * a
    elif direction == Direction.BEARISH:
        sl, tp = cur + sl_mult * a, cur - tp_mult * a
    else:
        sl, tp = cur - sl_mult * a, cur + tp_mult * a
    return Pattern(
        name=name, ptype=ptype, direction=direction,
        confidence=conf, timeframe=tf, timestamp=ts,
        entry=float(cur), stop_loss=float(sl), take_profit=float(tp),
        notes=notes, key_levels=levels or []
    )


# ================================================================
#  1. CANDLESTICK PATTERNS  (CandlePatterns engine from old code)
# ================================================================
