"""Broker-tick replay for point-in-time XAUUSD trade outcome research."""

from __future__ import annotations

from dataclasses import dataclass, asdict
import math
import pandas as pd
import numpy as np
from research_statistics import finite_number
from research_geometry import real_number


@dataclass(frozen=True)
class TickReplayOutcome:
    status: str
    side: str
    entry_time: str | None
    exit_time: str | None
    entry_price: float | None
    exit_price: float | None
    exit_reason: str
    pnl_price: float | None
    pnl_r: float | None
    mae_r: float | None
    mfe_r: float | None
    ticks_seen: int

    def to_dict(self) -> dict:
        return asdict(self)


def _outcome_ratio(value, risk, label):
    result = finite_number(value / risk, label)
    if result == 0 and value != 0:
        raise ValueError(label + " exceeds finite evidence precision")
    return result


def validate_ticks(ticks: pd.DataFrame) -> pd.DataFrame:
    """Validate executable bid/ask quotes and return a numeric view."""
    if not isinstance(ticks, pd.DataFrame):
        raise ValueError("Ticks must be a DataFrame")
    if not isinstance(ticks.index, pd.DatetimeIndex):
        raise ValueError("Tick index must be a DatetimeIndex")
    if ticks.index.tz is None or ticks.index.hasnans:
        raise ValueError("Tick index must be timezone-aware and contain no NaT")
    if not ticks.index.is_monotonic_increasing:
        raise ValueError("Ticks must be chronological")
    if not ticks.columns.is_unique:
        raise ValueError("Tick columns must be unique")
    missing = {"bid", "ask"}.difference(ticks.columns)
    if missing:
        raise ValueError(f"Missing tick columns: {sorted(missing)}")
    # Equal-time quotes retain source order. Never coerce boolean, temporal,
    # complex or container values into executable prices.
    def price(value):
        if isinstance(value, (complex, np.complexfloating, pd.Timestamp,
                pd.Timedelta, np.datetime64, np.timedelta64, np.ndarray,
                list, tuple, dict)):
            raise ValueError("Tick prices must be scalar real numbers")
        return finite_number(value, "tick price")
    out = ticks[["bid", "ask"]].apply(lambda col: col.map(price))
    finite = out.apply(lambda col: col.map(math.isfinite)).all(axis=1)
    invalid = (~finite) | (out["bid"] <= 0) | (out["ask"] <= 0)
    crossed = out["ask"] < out["bid"]
    if invalid.any():
        raise ValueError(f"{int(invalid.sum())} invalid tick quote(s)")
    if crossed.any():
        raise ValueError(f"{int(crossed.sum())} crossed tick quote(s)")
    return out


def replay_trade(
    ticks: pd.DataFrame,
    *,
    side: str,
    entry_not_before,
    stop_loss: float,
    take_profit: float,
    exit_not_after=None,
    slippage_per_side: float = 0.0,
) -> TickReplayOutcome:
    """Replay one structural trade using executable bid/ask quote order."""
    quotes = validate_ticks(ticks)
    side = str(side).upper()
    if side not in {"BUY", "SELL"}:
        raise ValueError("side must be BUY or SELL")
    slippage = real_number(slippage_per_side, "slippage_per_side")
    if slippage < 0:
        raise ValueError("slippage_per_side must be nonnegative")
    stop = real_number(stop_loss, "stop_loss")
    target = real_number(take_profit, "take_profit")
    if min(stop, target) <= 0:
        raise ValueError("Stop and target must be positive")
    start = pd.Timestamp(entry_not_before)
    if start.tzinfo is None:
        raise ValueError("entry_not_before must be timezone-aware")
    start = start.tz_convert(quotes.index.tz)
    if exit_not_after is not None:
        end = pd.Timestamp(exit_not_after)
        if end.tzinfo is None:
            raise ValueError("exit_not_after must be timezone-aware")
        end = end.tz_convert(quotes.index.tz)
        if end < start:
            raise ValueError("exit_not_after must not precede entry_not_before")
    else:
        end = None
    window = quotes.loc[quotes.index >= start]
    if end is not None:
        window = window.loc[window.index <= end]
    if window.empty:
        return _empty(side, "NO_ENTRY_TICK")

    first_time = window.index[0]
    first = window.iloc[0]
    entry = (
        float(first["ask"]) + slippage
        if side == "BUY"
        else float(first["bid"]) - slippage
    )
    entry = finite_number(entry, "executable entry")
    if entry <= 0:
        raise ValueError("Executable entry must be positive")
    valid = stop < entry < target if side == "BUY" else target < entry < stop
    if not valid:
        return TickReplayOutcome(
            "REJECTED", side, str(first_time), None, entry, None,
            "INVALID_ENTRY_GEOMETRY", None, None, None, None, 1,
        )
    risk = abs(entry - stop)
    adverse = favorable = 0.0
    exit_time = None
    exit_price = None
    reason = "TIME"
    seen = 0
    for timestamp, row in window.iterrows():
        seen += 1
        executable = float(row["bid"] if side == "BUY" else row["ask"])
        move = executable - entry if side == "BUY" else entry - executable
        adverse = min(adverse, move)
        favorable = max(favorable, move)
        if side == "BUY" and executable <= stop:
            exit_time, exit_price, reason = timestamp, executable - slippage, "STOP"
            break
        if side == "BUY" and executable >= target:
            # A sell-limit take profit cannot legally fill below its limit.
            exit_time, exit_price, reason = timestamp, target, "TARGET"
            break
        if side == "SELL" and executable >= stop:
            exit_time, exit_price, reason = timestamp, executable + slippage, "STOP"
            break
        if side == "SELL" and executable <= target:
            # A buy-limit take profit cannot legally fill above its limit.
            exit_time, exit_price, reason = timestamp, target, "TARGET"
            break
    if exit_time is None:
        if end is None or quotes.index[-1] < end:
            return TickReplayOutcome(
                "CENSORED", side, str(first_time), str(window.index[-1]),
                entry, None, "DATA_END", None, None,
                _outcome_ratio(abs(adverse), risk, "MAE R"),
                _outcome_ratio(favorable, risk, "MFE R"), seen,
            )
        exit_time = window.index[-1]
        last = window.iloc[-1]
        exit_price = float(last["bid"] if side == "BUY" else last["ask"])
        exit_price += -slippage if side == "BUY" else slippage
    if exit_price <= 0:
        raise ValueError("Executable exit must be positive")
    pnl = exit_price - entry if side == "BUY" else entry - exit_price
    return TickReplayOutcome(
        "COMPLETED", side, str(first_time), str(exit_time),
        entry, finite_number(exit_price, "exit price"), reason,
        finite_number(pnl, "pnl price"), _outcome_ratio(pnl, risk, "pnl R"),
        _outcome_ratio(abs(adverse), risk, "MAE R"), _outcome_ratio(favorable, risk, "MFE R"), seen,
    )


def _empty(side: str, reason: str) -> TickReplayOutcome:
    return TickReplayOutcome(
        "CENSORED", side, None, None, None, None, reason,
        None, None, None, None, 0,
    )