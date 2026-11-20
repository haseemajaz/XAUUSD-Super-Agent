"""Real-time signal lifecycle checks.

Technical patterns can remain detectable after their useful entry has passed.
This module prevents those patterns from being presented as live opportunities.
"""

from __future__ import annotations

from datetime import datetime, timezone
import math
from typing import Any
from research_geometry import real_number


TIMEFRAME_SECONDS = {
    "M1": 60, "M5": 300, "M15": 900, "M30": 1800,
    "H1": 3600, "H4": 14400, "D1": 86400, "W1": 604800,
}
MAX_AGE_BARS = {
    "M1": 3, "M5": 3, "M15": 3, "M30": 3,
    "H1": 3, "H4": 2, "D1": 2, "W1": 2,
}


def _seconds_between(later: datetime | None, earlier: datetime | None) -> float:
    if not isinstance(later, datetime) or not isinstance(earlier, datetime):
        raise ValueError("signal_time and as_of must be datetimes")
    if later.utcoffset() is None or earlier.utcoffset() is None:
        raise ValueError("signal_time and as_of must be timezone-aware")
    later = later.astimezone(timezone.utc)
    earlier = earlier.astimezone(timezone.utc)
    age = (later - earlier).total_seconds()
    if not math.isfinite(age):
        raise ValueError("Invalid signal age")
    return age


def evaluate_signal(
    *,
    direction: str,
    entry: float,
    stop_loss: float,
    take_profit: float,
    market_price: float,
    timeframe: str,
    signal_time: datetime | None = None,
    as_of: datetime | None = None,
    min_live_rr: float = 1.25,
    max_adverse_r: float = 0.50,
) -> dict[str, Any]:
    """Classify a signal as current, active, retest-ready, or expired."""
    direction = str(direction or "").upper()
    if direction not in {"BULLISH", "BEARISH"}:
        return {
            "accepted": True, "status": "CONTEXT",
            "reason": "Non-directional market context",
            "age_seconds": 0, "live_rr": None,
        }

    try:
        entry = real_number(entry, "entry")
        stop_loss = real_number(stop_loss, "stop_loss")
        take_profit = real_number(take_profit, "take_profit")
        market_price = real_number(market_price, "market_price")
    except (TypeError, ValueError, OverflowError):
        return {"accepted": False, "status": "INVALID", "reason": "Invalid price geometry"}

    if (
        not all(math.isfinite(value) for value in (
            entry, stop_loss, take_profit, market_price,
        ))
        or min(entry, stop_loss, take_profit, market_price) <= 0
    ):
        return {"accepted": False, "status": "INVALID", "reason": "Missing price geometry"}
    try:
        min_live_rr = real_number(min_live_rr, "min_live_rr")
        max_adverse_r = real_number(max_adverse_r, "max_adverse_r")
    except (TypeError, ValueError, OverflowError):
        min_live_rr = max_adverse_r = math.nan
    if (
        not math.isfinite(min_live_rr)
        or not math.isfinite(max_adverse_r)
        or min_live_rr < 0
        or max_adverse_r < 0
    ):
        return {
            "accepted": False, "status": "INVALID",
            "reason": "Invalid lifecycle thresholds",
        }

    if not isinstance(timeframe, str) or timeframe not in TIMEFRAME_SECONDS:
        return {
            "accepted": False, "status": "INVALID",
            "reason": f"Unsupported timeframe: {timeframe}",
        }
    try:
        age_seconds = _seconds_between(as_of, signal_time)
    except (ValueError, TypeError, OverflowError):
        return {
            "accepted": False, "status": "INVALID",
            "reason": "Missing or invalid signal timestamp",
        }
    if age_seconds < 0:
        return {
            "accepted": False, "status": "INVALID",
            "reason": "Signal timestamp is in the future",
            "age_seconds": round(age_seconds),
        }
    max_bars = MAX_AGE_BARS[timeframe]
    max_age = TIMEFRAME_SECONDS[timeframe] * max_bars
    if age_seconds > max_age:
        return {
            "accepted": False, "status": "EXPIRED",
            "reason": f"Signal is older than {max_bars} closed bars",
            "age_seconds": round(age_seconds),
        }

    if direction == "BULLISH":
        if not (stop_loss < entry < take_profit):
            return {"accepted": False, "status": "INVALID", "reason": "Invalid BUY geometry"}
        if market_price <= stop_loss:
            return {"accepted": False, "status": "STOPPED", "reason": "Stop level already passed"}
        if market_price >= take_profit:
            return {"accepted": False, "status": "TARGET_PASSED", "reason": "Target already passed"}
        adverse_r = max(0.0, entry - market_price) / (entry - stop_loss)
        live_risk = market_price - stop_loss
        remaining_reward = take_profit - market_price
        favorable = market_price > entry
    else:
        if not (take_profit < entry < stop_loss):
            return {"accepted": False, "status": "INVALID", "reason": "Invalid SELL geometry"}
        if market_price >= stop_loss:
            return {"accepted": False, "status": "STOPPED", "reason": "Stop level already passed"}
        if market_price <= take_profit:
            return {"accepted": False, "status": "TARGET_PASSED", "reason": "Target already passed"}
        adverse_r = max(0.0, market_price - entry) / (stop_loss - entry)
        live_risk = stop_loss - market_price
        remaining_reward = market_price - take_profit
        favorable = market_price < entry

    if not math.isfinite(adverse_r):
        return {"accepted": False, "status": "INVALID",
                "reason": "Lifecycle ratio exceeds finite arithmetic"}

    if adverse_r > max_adverse_r:
        return {
            "accepted": False, "status": "INVALIDATED",
            "reason": f"Price moved {adverse_r:.2f}R against the setup",
            "age_seconds": round(age_seconds),
        }

    live_rr = remaining_reward / live_risk if live_risk > 0 else 0.0
    if not math.isfinite(live_rr):
        return {"accepted": False, "status": "INVALID",
                "reason": "Lifecycle ratio exceeds finite arithmetic"}
    if live_rr < min_live_rr:
        return {
            "accepted": False, "status": "TOO_LATE",
            "reason": f"Only {live_rr:.2f}R reward remains from current price",
            "age_seconds": round(age_seconds), "live_rr": round(live_rr, 2),
        }

    original_risk = abs(entry - stop_loss)
    entry_distance_r = abs(market_price - entry) / original_risk
    if not math.isfinite(entry_distance_r):
        return {"accepted": False, "status": "INVALID",
                "reason": "Lifecycle ratio exceeds finite arithmetic"}
    if entry_distance_r <= 0.20:
        status = "NOW"
    elif favorable:
        status = "ACTIVE"
    else:
        status = "RETEST"

    reasons = {
        "NOW": "Price remains close to the intended entry",
        "ACTIVE": "Moving toward target with sufficient reward remaining",
        "RETEST": "Valid for a near-term retest",
    }
    return {
        "accepted": True, "status": status, "reason": reasons[status],
        "age_seconds": round(age_seconds), "live_rr": round(live_rr, 2),
        "entry_distance_r": round(entry_distance_r, 2),
    }