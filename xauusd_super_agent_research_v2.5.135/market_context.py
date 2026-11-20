"""Point-in-time market context and release-readiness controls.

The functions in this module are deterministic and side-effect free.  They do
not place orders or claim a calibrated probability; they describe the quality
of the evidence available to the research dashboard.
"""

from __future__ import annotations
from indicator_math import ema_series

from datetime import datetime, timezone
from typing import Mapping
from zoneinfo import ZoneInfo
from ledger_identity import utc_stamp, stored_stamp

import numpy as np
import pandas as pd


def _safe_float(value, fallback=0.0) -> float:
    try:
        result = float(value)
        return result if np.isfinite(result) else fallback
    except (TypeError, ValueError):
        return fallback


def _validated_prices(df: pd.DataFrame, columns: tuple[str, ...]) -> dict[str, pd.Series]:
    """Return finite, positive price columns or fail visibly on corrupt input."""
    if not isinstance(df, pd.DataFrame):
        raise ValueError("Market data must be a pandas DataFrame")
    missing = [column for column in columns if column not in df.columns]
    if missing:
        raise ValueError(f"Market data is missing columns: {', '.join(missing)}")
    result = {}
    for column in columns:
        try:
            values = pd.to_numeric(df[column], errors="raise").astype(float)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{column} contains non-numeric values") from exc
        if not np.isfinite(values.to_numpy()).all():
            raise ValueError(f"{column} contains non-finite values")
        if (values <= 0).any():
            raise ValueError(f"{column} must contain positive prices")
        result[column] = values
    if {"High", "Low"}.issubset(result) and (result["High"] < result["Low"]).any():
        raise ValueError("High must be greater than or equal to Low")
    if {"Open", "High", "Low", "Close"}.issubset(result):
        upper = pd.concat([result["Open"], result["Close"]], axis=1).max(axis=1)
        lower = pd.concat([result["Open"], result["Close"]], axis=1).min(axis=1)
        if (result["High"] < upper).any() or (result["Low"] > lower).any():
            raise ValueError("OHLC geometry is invalid")
    return result


def session_context(as_of=None) -> dict:
    """Return a DST-aware liquidity session without using host local time."""
    if as_of is None:
        moment = utc_stamp(datetime.now(timezone.utc), 'session evaluation time')
    elif isinstance(as_of, str):
        moment = stored_stamp(as_of, 'session evaluation time')
    else:
        moment = utc_stamp(as_of, 'session evaluation time')
    utc_hour = moment.hour + moment.minute / 60
    london = moment.astimezone(ZoneInfo("Europe/London"))
    new_york = moment.astimezone(ZoneInfo("America/New_York"))
    london_hour = london.hour + london.minute / 60
    ny_hour = new_york.hour + new_york.minute / 60
    london_active = 8 <= london_hour < 16
    ny_active = 8 <= ny_hour < 17
    if london_active and ny_active:
        name, quality = "LONDON/NEW YORK OVERLAP", "HIGH"
    elif london_active:
        name, quality = "LONDON", "GOOD"
    elif ny_active:
        name, quality = "NEW YORK", "GOOD"
    elif 17 <= ny_hour < 18:
        name, quality = "ROLLOVER", "AVOID"
    else:
        name, quality = "ASIA / OFF-HOURS", "SELECTIVE"
    return {
        "name": name,
        "quality": quality,
        "evaluated_utc": moment.isoformat(),
        "utc_hour": round(utc_hour, 2),
        "london_local_hour": round(london_hour, 2),
        "new_york_local_hour": round(ny_hour, 2),
        "note": (
            "DST-aware London/New York windows; broker holidays and daily "
            "maintenance can still differ."
        ),
    }


def volatility_context(df: pd.DataFrame, period: int = 14) -> dict:
    """Classify current ATR against its own trailing point-in-time history."""
    if isinstance(period, bool) or not isinstance(period, int) or period < 2:
        raise ValueError("period must be an integer of at least 2")
    if df is None or len(df) < period + 30:
        return {"regime": "UNKNOWN", "percentile": 50, "atr": 0.0, "ratio": 1.0}
    prices = _validated_prices(df, ("High", "Low", "Close"))
    high, low, close = prices["High"], prices["Low"], prices["Close"]
    tr = pd.concat(
        [high - low, (high - close.shift()).abs(), (low - close.shift()).abs()],
        axis=1,
    ).max(axis=1)
    atr = tr.rolling(period).mean().dropna()
    current = _safe_float(atr.iloc[-1])
    history = atr.tail(120)
    median = _safe_float(history.median(), current)
    percentile = int(round(float((history <= current).mean() * 100)))
    if percentile >= 85:
        regime = "EXTREME"
    elif percentile >= 65:
        regime = "EXPANDING"
    elif percentile <= 20:
        regime = "COMPRESSED"
    else:
        regime = "NORMAL"
    return {
        "regime": regime,
        "percentile": percentile,
        "atr": round(current, 3),
        "ratio": round(current / median, 2) if median > 0 else 1.0,
        "note": "ATR percentile uses trailing bars only.",
    }


def multi_timeframe_context(
    chart_data: Mapping[str, pd.DataFrame], direction: str
) -> dict:
    """Measure directional EMA20/EMA50 alignment across available timeframes."""
    direction = str(direction).upper()
    if direction not in {"LONG", "SHORT"}:
        raise ValueError("direction must be LONG or SHORT")
    if not isinstance(chart_data, Mapping):
        raise ValueError("chart_data must be a timeframe mapping")
    votes, details = [], []
    desired = 1 if direction == "LONG" else -1
    weights = {"M5": 1, "M15": 2, "H1": 3, "H4": 4}
    for timeframe in ("M5", "M15", "H1", "H4"):
        df = chart_data.get(timeframe)
        if df is None or len(df) < 55:
            continue
        close = _validated_prices(df, ("Close",))["Close"]
        ema20 = _safe_float(ema_series(close,20).iloc[-1])
        ema50_series = ema_series(close,50)
        ema50 = _safe_float(ema50_series.iloc[-1])
        slope = ema50 - _safe_float(ema50_series.iloc[-6], ema50)
        vote = 1 if close.iloc[-1] > ema20 > ema50 and slope > 0 else (
            -1 if close.iloc[-1] < ema20 < ema50 and slope < 0 else 0
        )
        votes.append((vote, weights.get(timeframe, 1)))
        details.append(
            {
                "timeframe": timeframe,
                "bias": "BULLISH" if vote > 0 else "BEARISH" if vote < 0 else "MIXED",
                "aligned": vote == desired,
            }
        )
    total_weight = sum(weight for _, weight in votes) or 1
    signed = sum(vote * weight for vote, weight in votes) / total_weight
    directional = signed * desired
    label = (
        "UNKNOWN"
        if not details
        else "ALIGNED"
        if directional >= 0.45
        else "CONFLICTING"
        if directional <= -0.25
        else "MIXED"
    )
    return {
        "label": label,
        "alignment_score": round(directional, 2),
        "aligned_count": sum(1 for item in details if item["aligned"]),
        "available_count": len(details),
        "details": details,
    }


def evaluate_readiness(
    opportunity: dict,
    *,
    spread: float = 0.0,
    atr: float = 0.0,
    session: dict | None = None,
    volatility: dict | None = None,
    mtf: dict | None = None,
) -> dict:
    """Apply transparent research gates to an opportunity."""
    session = session or {}
    volatility = volatility or {}
    mtf = mtf or {}
    spread_value = _safe_float(spread, float("nan"))
    atr_value = _safe_float(atr, float("nan"))
    costs_valid = (
        np.isfinite(spread_value)
        and spread_value >= 0
        and np.isfinite(atr_value)
        and atr_value > 0
    )
    spread_ratio = spread_value / atr_value if costs_valid else float("inf")
    session_quality = session.get("quality")
    volatility_regime = volatility.get("regime")
    mtf_label = mtf.get("label")
    checks = [
        ("state", opportunity.get("state") == "TRIGGERED", "Trigger not confirmed"),
        ("score", _safe_float(opportunity.get("score")) >= 70, "Score below 70"),
        ("reward_risk", _safe_float(opportunity.get("estimated_rr")) >= 1.5, "R:R below 1.5"),
        ("market_cost_inputs", costs_valid, "Invalid spread or ATR input"),
        ("spread", spread_ratio <= 0.12, "Spread exceeds 0.12 ATR"),
        (
            "session_available",
            session_quality in {"HIGH", "GOOD", "SELECTIVE", "AVOID"},
            "Session context unavailable",
        ),
        ("session", session_quality != "AVOID", "Rollover window"),
        (
            "volatility_available",
            volatility_regime in {"COMPRESSED", "NORMAL", "EXPANDING", "EXTREME"},
            "Volatility context unavailable",
        ),
        ("volatility", volatility_regime != "EXTREME", "Extreme ATR regime"),
        (
            "mtf_available",
            mtf_label in {"ALIGNED", "MIXED", "CONFLICTING"},
            "Higher-timeframe context unavailable",
        ),
        ("mtf", mtf_label != "CONFLICTING", "Higher-timeframe conflict"),
    ]
    gates = [
        {"name": name, "passed": bool(passed), "reason": "" if passed else reason}
        for name, passed, reason in checks
    ]
    failures = [gate["reason"] for gate in gates if not gate["passed"]]
    hard_blockers = {
        "R:R below 1.5",
        "Invalid spread or ATR input",
        "Spread exceeds 0.12 ATR",
        "Rollover window",
    }
    if not failures:
        status = "RELEASE CANDIDATE"
    elif any(reason in hard_blockers for reason in failures):
        status = "BLOCKED"
    else:
        status = "WAIT"
    return {
        "status": status,
        "passed": not failures,
        "gates": gates,
        "blockers": failures,
        "spread_atr": round(spread_ratio, 3) if np.isfinite(spread_ratio) else None,
        "note": "Research gate only; execution remains disabled.",
    }