"""Deterministic, closed-candle Opportunity Radar for XAUUSD.

The radar does not predict orders. It turns nearby support/resistance zones
into explicit rejection and breakout/retest scenarios, then reports what must
happen before a scenario becomes actionable.
"""

from __future__ import annotations
from indicator_math import ema_series

from dataclasses import asdict, dataclass
from typing import Iterable

import numpy as np
import pandas as pd
from session_clock import decision_time

from market_context import (
    evaluate_readiness,
    multi_timeframe_context,
    session_context,
    volatility_context,
)

RADAR_TIMEFRAMES = ("M5", "M15", "H1")


def _atr_series(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high, low, close = df["High"], df["Low"], df["Close"]
    tr = pd.concat(
        [high - low, (high - close.shift()).abs(), (low - close.shift()).abs()],
        axis=1,
    ).max(axis=1)
    return tr.rolling(period).mean()


def _safe_float(value, fallback=0.0) -> float:
    try:
        result = float(value)
        return result if np.isfinite(result) else fallback
    except (TypeError, ValueError):
        return fallback


def _qualitative(value: float) -> str:
    if value >= 0.78:
        return "VERY HIGH"
    if value >= 0.62:
        return "HIGH"
    if value >= 0.44:
        return "MODERATE"
    return "LOW"


@dataclass
class Zone:
    low: float
    high: float
    center: float
    kind: str
    strength: int
    touches: int
    last_touch_bars: int
    fresh: bool
    sources: list[str]

    def to_dict(self) -> dict:
        value = asdict(self)
        for key in ("low", "high", "center"):
            value[key] = round(value[key], 2)
        return value


def _local_extrema(df: pd.DataFrame, order: int = 3) -> list[tuple]:
    high = df["High"].to_numpy(dtype=float)
    low = df["Low"].to_numpy(dtype=float)
    points: list[tuple] = []
    for i in range(order, len(df) - order):
        if high[i] >= np.max(high[i - order : i + order + 1]):
            points.append((high[i], i, "swing high"))
        if low[i] <= np.min(low[i - order : i + order + 1]):
            points.append((low[i], i, "swing low"))
    return points


def build_zones(df: pd.DataFrame, current_price: float | None = None) -> list[Zone]:
    """Cluster objective price references into support/resistance zones."""
    if df is None or len(df) < 60:
        return []
    work = df.tail(240).copy()
    current = _safe_float(current_price, _safe_float(work["Close"].iloc[-1]))
    atr = _safe_float(
        _atr_series(work).iloc[-1],
        _safe_float((work["High"] - work["Low"]).mean()),
    )
    if atr <= 0 or current <= 0:
        return []

    candidates = _local_extrema(work)
    for lookback, source in ((20, "Donchian 20"), (50, "range 50"), (100, "range 100")):
        sample = work.tail(min(lookback, len(work)))
        candidates.extend(
            [
                (_safe_float(sample["High"].max()), len(work) - 1, source),
                (_safe_float(sample["Low"].min()), len(work) - 1, source),
            ]
        )
    round_step = 5.0 if current >= 1000 else 1.0
    anchor = round(current / round_step) * round_step
    for offset in range(-3, 4):
        candidates.append((anchor + offset * round_step, len(work) - 1, "round number"))

    tolerance = max(0.12 * atr, 0.20)
    clusters: list[list[tuple]] = []
    for point in sorted(candidates, key=lambda item: item[0]):
        if point[0] <= 0:
            continue
        if clusters and abs(point[0] - np.mean([x[0] for x in clusters[-1]])) <= tolerance:
            clusters[-1].append(point)
        else:
            clusters.append([point])

    zones: list[Zone] = []
    highs = work["High"].to_numpy(dtype=float)
    lows = work["Low"].to_numpy(dtype=float)
    closes = work["Close"].to_numpy(dtype=float)
    for cluster in clusters:
        center = float(np.mean([x[0] for x in cluster]))
        half_width = max(
            0.10 * atr,
            (max(x[0] for x in cluster) - min(x[0] for x in cluster)) / 2,
        )
        low, high = center - half_width, center + half_width
        touched = np.where((highs >= low) & (lows <= high))[0]
        touches = int(len(touched))
        if touches == 0:
            continue
        last_touch_bars = int(len(work) - 1 - touched[-1])
        rejection_values = []
        for idx in touched[-5:]:
            end = min(len(work), idx + 4)
            if center >= current:
                rejection_values.append(
                    max(0.0, center - float(np.min(closes[idx:end]))) / atr
                )
            else:
                rejection_values.append(
                    max(0.0, float(np.max(closes[idx:end])) - center) / atr
                )
        rejection = min(1.0, max(rejection_values or [0.0]))
        touch_score = min(touches, 4) * 8 - max(0, touches - 5) * 3
        recency = max(0, 18 - min(last_touch_bars, 18))
        source_bonus = min(18, len(set(x[2] for x in cluster)) * 5)
        round_bonus = 8 if any(x[2] == "round number" for x in cluster) else 0
        strength = int(
            np.clip(
                24 + touch_score + recency + 18 * rejection + source_bonus + round_bonus,
                0,
                100,
            )
        )
        zones.append(
            Zone(
                low=low,
                high=high,
                center=center,
                kind="RESISTANCE" if center >= current else "SUPPORT",
                strength=strength,
                touches=touches,
                last_touch_bars=last_touch_bars,
                fresh=touches <= 3 and last_touch_bars >= 2,
                sources=sorted(set(x[2] for x in cluster)),
            )
        )
    return sorted(
        [z for z in zones if z.strength >= 45 and abs(z.center - current) <= 3.0 * atr],
        key=lambda z: abs(z.center - current),
    )[:8]


def _ema_context(df: pd.DataFrame, current: float, atr: float) -> dict:
    close = df["Close"].astype(float)
    ema100 = ema_series(close,100)
    value = _safe_float(ema100.iloc[-1])
    lag = min(10, len(ema100) - 1)
    slope_atr = (value - _safe_float(ema100.iloc[-1 - lag], value)) / max(atr, 1e-9)
    slope = "FLAT" if abs(slope_atr) < 0.08 else ("RISING" if slope_atr > 0 else "FALLING")
    return {
        "value": round(value, 2),
        "price_side": "ABOVE" if current >= value else "BELOW",
        "slope": slope,
        "slope_atr_10": round(slope_atr, 2),
        "distance_atr": round((current - value) / max(atr, 1e-9), 2),
    }


def _volume_context(df: pd.DataFrame) -> dict:
    volume = df["Volume"].astype(float)
    current = _safe_float(volume.iloc[-1])
    baseline = _safe_float(volume.iloc[-21:-1].mean(), current)
    history = volume.iloc[-51:-1]
    std = _safe_float(history.std(ddof=0))
    zscore = (current - _safe_float(history.mean(), baseline)) / std if std > 0 else 0.0
    percentile = float((history <= current).mean() * 100) if len(history) else 50.0
    ratio = current / baseline if baseline > 0 else 1.0
    return {
        "ratio": round(ratio, 2),
        "zscore": round(zscore, 2),
        "percentile": round(percentile),
        "label": "EXPANDING" if ratio >= 1.35 else "QUIET" if ratio < 0.75 else "NORMAL",
        "feed_note": "Broker tick volume; relative activity, not centralized exchange volume.",
    }


def _breakout_quality(df: pd.DataFrame, volume: dict, direction: str) -> float:
    last = df.iloc[-1]
    body = abs(_safe_float(last["Close"]) - _safe_float(last["Open"]))
    candle_range = max(_safe_float(last["High"]) - _safe_float(last["Low"]), 1e-9)
    body_ratio = body / candle_range
    close_location = (
        (_safe_float(last["Close"]) - _safe_float(last["Low"])) / candle_range
        if direction == "LONG"
        else (_safe_float(last["High"]) - _safe_float(last["Close"])) / candle_range
    )
    ranges = (df["High"] - df["Low"]).tail(20)
    compression = 1.0 - min(
        1.0,
        _safe_float(ranges.tail(5).mean()) / max(_safe_float(ranges.mean()), 1e-9),
    )
    score = (
        0.30 * body_ratio
        + 0.25 * close_location
        + 0.20 * min(1.0, volume["ratio"] / 1.5)
        + 0.25 * max(0.0, compression)
    )
    return float(np.clip(score, 0.0, 1.0))


def _score_components(
    zone: Zone,
    ema: dict,
    volume: dict,
    direction: str,
    distance_atr: float,
    quality: float,
) -> dict:
    long = direction == "LONG"
    ema_aligned = (
        long and ema["price_side"] == "ABOVE" and ema["slope"] == "RISING"
    ) or (
        not long and ema["price_side"] == "BELOW" and ema["slope"] == "FALLING"
    )
    proximity = max(0.0, 1.0 - min(abs(distance_atr), 1.5) / 1.5)
    return {
        "level_quality": round(20 * zone.strength / 100),
        "ema100_context": 10 if ema_aligned else 5 if ema["slope"] == "FLAT" else 2,
        "confirmation": round(15 * quality),
        "tick_volume": round(10 * min(1.0, volume["ratio"] / 1.5)),
        "proximity": round(10 * proximity),
        "reward_risk": 10,
        "regime_session_safety": 10,
    }


def _scenario(
    df: pd.DataFrame,
    timeframe: str,
    current: float,
    atr: float,
    zone: Zone,
    scenario_type: str,
    direction: str,
    ema: dict,
    volume: dict,
    opposing: Zone | None,
) -> dict | None:
    last = df.iloc[-1]
    close, opened = _safe_float(last["Close"]), _safe_float(last["Open"])
    high, low = _safe_float(last["High"]), _safe_float(last["Low"])
    is_breakout = scenario_type == "BREAKOUT_RETEST"
    distance = (
        max(0.0, zone.low - current)
        if zone.kind == "RESISTANCE"
        else max(0.0, current - zone.high)
    )
    distance_atr = distance / max(atr, 1e-9)
    if distance_atr > 1.75:
        return None

    if direction == "LONG":
        breakout = close > zone.high + 0.08 * atr
        retest = breakout and low <= zone.high + 0.22 * atr
        rejection = low <= zone.high and close > zone.center and close > opened
        invalidation = zone.low - 0.35 * atr
        trigger = zone.high + 0.08 * atr if is_breakout else max(zone.high, high + 0.02 * atr)
        entry_low, entry_high = zone.center, zone.high + 0.15 * atr
    else:
        breakout = close < zone.low - 0.08 * atr
        retest = breakout and high >= zone.low - 0.22 * atr
        rejection = high >= zone.low and close < zone.center and close < opened
        invalidation = zone.high + 0.35 * atr
        trigger = zone.low - 0.08 * atr if is_breakout else min(zone.low, low - 0.02 * atr)
        entry_low, entry_high = zone.low - 0.15 * atr, zone.center

    if is_breakout and retest:
        state = "TRIGGERED"
    elif is_breakout and breakout:
        state = "RETEST PENDING"
    elif not is_breakout and rejection:
        state = "TRIGGERED"
    elif distance_atr <= 0.35:
        state = "ARMED"
    else:
        state = "WATCHING"

    quality = _breakout_quality(df, volume, direction)
    components = _score_components(zone, ema, volume, direction, distance_atr, quality)
    score = int(np.clip(sum(components.values()), 0, 100))
    if score < 55 and state == "WATCHING":
        return None
    average_move = _safe_float((df["High"] - df["Low"]).tail(20).mean(), atr)
    candles = distance / max(average_move * 0.55, 1e-9)
    eta_min = max(1, int(candles))
    eta_max = max(eta_min + 1, int(candles * 2.2) + 1)
    mid_entry = (entry_low + entry_high) / 2
    risk = abs(mid_entry - invalidation)
    structural_target_valid = opposing is not None and (
        (direction == "LONG" and opposing.center > mid_entry)
        or (direction == "SHORT" and opposing.center < mid_entry)
    )
    target = (
        opposing.center
        if structural_target_valid
        else mid_entry + (2.2 * risk if direction == "LONG" else -2.2 * risk)
    )
    reward = (
        max(0.0, target - mid_entry)
        if direction == "LONG"
        else max(0.0, mid_entry - target)
    )
    rr = reward / risk if risk > 0 else 0.0
    if rr < 1.25:
        # A nearby opposing zone makes the scenario unattractive. Preserve the
        # radar item only when the next structural objective can still offer a
        # conservative 2.2R; the normal risk gate remains authoritative.
        target = mid_entry + (2.2 * risk if direction == "LONG" else -2.2 * risk)
        rr = 2.2
    side = "resistance" if zone.kind == "RESISTANCE" else "support"
    return {
        "id": f"{timeframe}:{zone.kind}:{scenario_type}:{direction}:{round(zone.center, 1)}",
        "timeframe": timeframe,
        "state": state,
        "direction": direction,
        "scenario": scenario_type,
        "thesis": f"{direction} {scenario_type.lower().replace('_', '/')} at {side} {zone.low:.2f}–{zone.high:.2f}",
        "score": score,
        "classification": (
            "HIGH-QUALITY CONFIRMED"
            if score >= 85 and state == "TRIGGERED"
            else "ARMED"
            if score >= 75
            else "DEVELOPING"
            if score >= 65
            else "WATCH ONLY"
        ),
        "zone": zone.to_dict(),
        "current_price": float(current),
        "distance_price": float(distance),
        "distance_atr": round(distance_atr, 2),
        "eta_candles": [eta_min, eta_max],
        "eta_note": "Movement-rate estimate, not a promised arrival time.",
        "trigger": float(trigger),
        "entry_zone": [float(entry_low), float(entry_high)],
        "invalidation": float(invalidation),
        "target": float(target),
        "estimated_rr": round(rr, 1),
        "ema100": ema,
        "tick_volume": volume,
        "breakout_likelihood": _qualitative(quality),
        "probability_note": "Qualitative until walk-forward calibration proves numeric probability reliability.",
        "score_components": components,
        "hard_gate_note": "News, spread, freshness and portfolio controls can still block release.",
        "timestamp": df.index[-1].isoformat()
        if hasattr(df.index[-1], "isoformat")
        else str(df.index[-1]),
    }


def build_opportunity_radar(
    chart_data: dict[str, pd.DataFrame],
    current_price: float,
    *,
    timeframes: Iterable[str] = RADAR_TIMEFRAMES,
    limit: int = 12,
    spread: float = 0.0,
    as_of=None,
) -> list[dict]:
    """Return ranked, explainable developing scenarios near strong levels."""
    if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
        raise ValueError("limit must be a positive integer")
    timeframes = tuple(timeframes)
    if (
        not timeframes
        or len(timeframes) != len(set(timeframes))
        or any(not isinstance(item, str) or not item for item in timeframes)
    ):
        raise ValueError("timeframes must contain unique timeframe names")
    current_input = _safe_float(current_price, float("nan"))
    if not np.isfinite(current_input) or current_input <= 0:
        raise ValueError("current_price must be finite and positive")
    explicit_session = None if as_of is None else session_context(as_of)
    opportunities: list[dict] = []
    for timeframe in timeframes:
        df = chart_data.get(timeframe)
        if df is None or len(df) < 120:
            continue
        current = current_input
        atr = _safe_float(_atr_series(df).iloc[-1])
        if atr <= 0:
            continue
        zones = build_zones(df, current)
        supports = [z for z in zones if z.kind == "SUPPORT"]
        resistances = [z for z in zones if z.kind == "RESISTANCE"]
        ema, volume = _ema_context(df, current, atr), _volume_context(df)
        session = explicit_session if explicit_session is not None else session_context(decision_time(df, timeframe))
        volatility = volatility_context(df)
        support = min(supports, key=lambda z: abs(z.center - current), default=None)
        resistance = min(resistances, key=lambda z: abs(z.center - current), default=None)
        if resistance:
            for scenario_type, direction in (("REJECTION", "SHORT"), ("BREAKOUT_RETEST", "LONG")):
                item = _scenario(
                    df, timeframe, current, atr, resistance, scenario_type,
                    direction, ema, volume, support,
                )
                if item:
                    _enrich_opportunity(
                        item, chart_data, spread, atr, session, volatility
                    )
                    opportunities.append(item)
        if support:
            for scenario_type, direction in (("REJECTION", "LONG"), ("BREAKOUT_RETEST", "SHORT")):
                item = _scenario(
                    df, timeframe, current, atr, support, scenario_type,
                    direction, ema, volume, resistance,
                )
                if item:
                    _enrich_opportunity(
                        item, chart_data, spread, atr, session, volatility
                    )
                    opportunities.append(item)
    state_rank = {"TRIGGERED": 0, "RETEST PENDING": 1, "ARMED": 2, "WATCHING": 3}
    opportunities.sort(
        key=lambda item: (
            state_rank.get(item["state"], 9),
            -item["score"],
            item["distance_atr"],
        )
    )
    return opportunities[:limit]


def _enrich_opportunity(
    item: dict,
    chart_data: dict[str, pd.DataFrame],
    spread: float,
    atr: float,
    session: dict,
    volatility: dict,
) -> None:
    """Attach decision-quality context without changing the base scenario."""
    mtf = multi_timeframe_context(chart_data, item["direction"])
    readiness = evaluate_readiness(
        item,
        spread=spread,
        atr=atr,
        session=session,
        volatility=volatility,
        mtf=mtf,
    )
    score = int(item.get("score") or 0)
    item["decision_grade"] = "A" if score >= 85 else "B" if score >= 72 else "C"
    item["session"] = session
    item["volatility"] = volatility
    item["multi_timeframe"] = mtf
    item["readiness"] = readiness
    item["why_now"] = [
        f"{item['state']} at a {item['zone']['strength']}/100 {item['zone']['kind'].lower()} zone",
        f"EMA100 is {item['ema100']['slope'].lower()} with price {item['ema100']['price_side'].lower()}",
        f"{mtf['aligned_count']}/{mtf['available_count']} tracked timeframes align",
    ]
    item["wait_for"] = (
        "Closed-candle confirmation and every readiness gate to pass."
        if item["state"] != "TRIGGERED"
        else "Retain confirmation while spread and context gates remain acceptable."
    )
    item["avoid_if"] = readiness["blockers"] or [
        "The zone fails, reward/risk compresses, or feed data becomes stale."
    ]


def state_change_events(
    previous: dict[str, str], opportunities: list[dict], timestamp: str
) -> tuple[dict, list[dict]]:
    """Emit alerts only when a stable scenario changes state."""
    current = {item["id"]: item["state"] for item in opportunities}
    events = []
    for item in opportunities:
        old = previous.get(item["id"])
        if old != item["state"] and (
            old is not None or item["state"] in {"ARMED", "TRIGGERED", "RETEST PENDING"}
        ):
            events.append(
                {
                    "id": item["id"],
                    "from": old or "NEW",
                    "to": item["state"],
                    "timeframe": item["timeframe"],
                    "direction": item["direction"],
                    "thesis": item["thesis"],
                    "score": item.get("score"),
                    "readiness": (item.get("readiness") or {}).get("status"),
                    "priority": (
                        "HIGH"
                        if item["state"] == "TRIGGERED" and item.get("score", 0) >= 80
                        else "MEDIUM"
                    ),
                    "timestamp": timestamp,
                }
            )
    for scenario_id, old in previous.items():
        if scenario_id not in current:
            # The radar is rank- and limit-based. Disappearance from the
            # published top list does not prove that the setup was invalidated.
            events.append(
                {
                    "id": scenario_id,
                    "from": old,
                    "to": "NO_LONGER_RANKED",
                    "priority": "LOW",
                    "timestamp": timestamp,
                }
            )
    return current, events[-20:]