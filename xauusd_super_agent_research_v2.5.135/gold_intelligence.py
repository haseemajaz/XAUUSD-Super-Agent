"""Optional, point-in-time gold macro and positioning intelligence.

This module is the XAUUSD analogue of the BTC application's derivatives and
cross-venue context. Inputs are analyst-verified CSV observations; missing or
stale context never blocks the MT5 scanner and values are never invented.
"""
from __future__ import annotations
from indicator_math import ema_series

from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
import csv
import json
import math

import pandas as pd
import numpy as np
from app_paths import PROJECT_ROOT
from app_paths import atomic_write_json


def _number(value):
    if isinstance(value, (bool, np.bool_)):
        return None
    try:
        parsed = float(value)
        return parsed if math.isfinite(parsed) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _bounded_number(value, minimum, maximum):
    parsed = _number(value)
    return parsed if parsed is not None and minimum <= parsed <= maximum else None


def _nonnegative_number(value):
    parsed = _number(value)
    return parsed if parsed is not None and parsed >= 0 else None


def _utc(value):
    if not isinstance(value, (str, datetime, pd.Timestamp)):
        raise ValueError("Context timestamps must be explicit timezone-aware values")
    try:
        stamp = pd.Timestamp(value)
        if pd.isna(stamp) or stamp.tzinfo is None:
            raise ValueError("Context timestamps must be present and timezone-aware")
        if stamp.nanosecond:
            raise ValueError("Context timestamps cannot lose submicrosecond precision")
        return stamp.tz_convert("UTC").to_pydatetime()
    except (TypeError, OverflowError) as exc:
        raise ValueError("Invalid context timestamp") from exc


def _age_window(value):
    max_age = _number(value)
    if max_age is None or max_age <= 0:
        raise ValueError("max_age_hours must be a positive finite number")
    try:
        return timedelta(hours=max_age)
    except OverflowError as exc:
        raise ValueError("max_age_hours exceeds supported duration") from exc


@dataclass(frozen=True)
class GoldContext:
    time_utc: datetime
    dxy_change_pct: float | None = None
    us10y_change_bps: float | None = None
    real_yield_change_bps: float | None = None
    futures_volume_ratio: float | None = None
    cot_managed_money_percentile: float | None = None
    options_iv_rank_pct: float | None = None
    put_call_oi_ratio: float | None = None
    dxy_gold_corr_60d: float | None = None
    real_yield_gold_corr_60d: float | None = None
    source: str = ""

    def to_dict(self):
        value = asdict(self)
        value["time_utc"] = self.time_utc.isoformat()
        return value


@dataclass(frozen=True)
class GoldIntelligence:
    generated_utc: str
    bias: str
    confidence: float
    risk_state: str
    data_quality: float
    technical_score: float
    macro_score: float | None
    posture: str
    reasons: list[str]
    warnings: list[str]
    missing_inputs: list[str]
    context: dict
    note: str
    context_status: str = "UNAVAILABLE"
    evaluated_utc: str = ""

    def to_dict(self):
        return asdict(self)


def load_gold_context(
    path="data/gold_context.csv", *, as_of=None, max_age_hours=36.0
) -> GoldContext | None:
    """Load the latest non-future, non-stale verified observation."""
    age_window = _age_window(max_age_hours)
    now = _utc(datetime.now(timezone.utc) if as_of is None else as_of)
    path = Path(path)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    if not path.exists():
        return None
    rows, seen = [], set()
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle, strict=True)
        headers = reader.fieldnames or []
        if not headers or "time_utc" not in headers:
            raise ValueError("Gold CSV requires a time_utc header")
        if len(headers) != len(set(headers)):
            raise ValueError("Gold CSV contains duplicate headers")
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError("Gold CSV contains extra or missing columns")
            stamp = _utc(row.get("time_utc"))
            if stamp in seen:
                raise ValueError("Gold CSV contains duplicate observation timestamps")
            seen.add(stamp)
            if stamp <= now:
                rows.append((stamp, row))
    if not rows:
        return None
    stamp, row = max(rows, key=lambda item: item[0])
    if now - stamp > age_window:
        return None
    return GoldContext(
        time_utc=stamp,
        dxy_change_pct=_number(row.get("dxy_change_pct")),
        us10y_change_bps=_number(row.get("us10y_change_bps")),
        real_yield_change_bps=_number(row.get("real_yield_change_bps")),
        futures_volume_ratio=_nonnegative_number(row.get("futures_volume_ratio")),
        cot_managed_money_percentile=_bounded_number(
            row.get("cot_managed_money_percentile"), 0, 100
        ),
        options_iv_rank_pct=_bounded_number(
            row.get("options_iv_rank_pct"), 0, 100
        ),
        put_call_oi_ratio=_nonnegative_number(row.get("put_call_oi_ratio")),
        dxy_gold_corr_60d=_bounded_number(
            row.get("dxy_gold_corr_60d"), -1, 1
        ),
        real_yield_gold_corr_60d=_bounded_number(
            row.get("real_yield_gold_corr_60d"), -1, 1
        ),
        source=str(row.get("source") or ""),
    )


def _technical_score(df_map):
    if df_map is not None and not isinstance(df_map, dict):
        raise ValueError("df_map must be a timeframe dictionary")
    values = []
    weights = {"M15": 1, "H1": 2, "H4": 3, "D1": 4, "W1": 5}
    for timeframe, weight in weights.items():
        df = (df_map or {}).get(timeframe)
        if df is None:
            continue
        if not isinstance(df, pd.DataFrame):
            raise ValueError(f"{timeframe} market data must be a DataFrame")
        if len(df) < 55:
            continue
        if "Close" not in df.columns:
            raise ValueError(f"{timeframe} market data requires a Close column")
        if not df.columns.is_unique:
            raise ValueError(f"{timeframe} market data contains duplicate columns")
        if df["Close"].map(lambda value: isinstance(value, (bool, np.bool_))).any():
            raise ValueError(f"{timeframe} Close cannot contain boolean prices")
        if (pd.api.types.is_datetime64_any_dtype(df["Close"])
                or pd.api.types.is_timedelta64_dtype(df["Close"])):
            raise ValueError(f"{timeframe} Close cannot contain temporal values as prices")
        try:
            close = pd.to_numeric(df["Close"], errors="raise").astype(float)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{timeframe} Close contains non-numeric values") from exc
        if not close.map(math.isfinite).all() or (close <= 0).any():
            raise ValueError(f"{timeframe} Close must contain finite positive prices")
        ema20 = ema_series(close,20).iloc[-1]
        ema50 = ema_series(close,50).iloc[-1]
        direction = 1 if close.iloc[-1] > ema20 > ema50 else (
            -1 if close.iloc[-1] < ema20 < ema50 else 0
        )
        values.append((direction, weight))
    total = sum(weight for _, weight in values) or 1
    return sum(value * weight for value, weight in values) / total * 100


def _validate_context(context):
    if not isinstance(context, GoldContext):
        raise ValueError("context must be a GoldContext")
    timestamp = _utc(context.time_utc)
    normalized = {}
    if not isinstance(context.source, str):
        raise ValueError("Context source must be a string")
    ranges = {
        "futures_volume_ratio": (0, math.inf),
        "cot_managed_money_percentile": (0, 100),
        "options_iv_rank_pct": (0, 100),
        "put_call_oi_ratio": (0, math.inf),
        "dxy_gold_corr_60d": (-1, 1),
        "real_yield_gold_corr_60d": (-1, 1),
    }
    for name, (minimum, maximum) in ranges.items():
        value = getattr(context, name)
        if value is None:
            continue
        parsed = _number(value)
        if parsed is None or not minimum <= parsed <= maximum:
            raise ValueError(f"{name} is outside its valid range")
        normalized[name] = parsed
    for name in ("dxy_change_pct", "us10y_change_bps", "real_yield_change_bps"):
        value = getattr(context, name)
        if value is not None:
            parsed = _number(value)
            if parsed is None:
                raise ValueError(f"{name} must be finite and non-boolean")
            normalized[name] = parsed
    return replace(context, time_utc=timestamp, **normalized)


def build_gold_intelligence(df_map, context: GoldContext | None = None, *, as_of=None,
                            max_age_hours=36.0, context_error=None):
    """Synthesize technical and optional macro evidence without execution."""
    now = _utc(datetime.now(timezone.utc) if as_of is None else as_of)
    age_window = _age_window(max_age_hours)
    context_warnings = []
    context_status = "AVAILABLE" if context is not None else "UNAVAILABLE"
    if context_error is not None:
        if not isinstance(context_error, str) or not context_error.strip() or context is not None:
            raise ValueError("context_error requires an unavailable context and a nonempty string")
        context_status = "INVALID"
        context_warnings.append(context_error)
    if context is not None:
        context = _validate_context(context)
        if context.time_utc > now:
            context = None
            context_status = "FUTURE"
            context_warnings.append("Future macro observation excluded from point-in-time evidence")
        elif now - context.time_utc > age_window:
            context = None
            context_status = "STALE"
            context_warnings.append("Stale macro observation excluded from point-in-time evidence")
    technical = _technical_score(df_map)
    reasons, warnings, missing = [], [], []
    macro_parts = []
    if context is None:
        missing.append("gold_context")
    else:
        if (
            context.dxy_change_pct is not None
            and context.dxy_gold_corr_60d is not None
            and abs(context.dxy_gold_corr_60d) >= 0.20
        ):
            macro_parts.append(max(
                -30, min(
                    30,
                    context.dxy_change_pct
                    * context.dxy_gold_corr_60d
                    * 20,
                )
            ))
            reasons.append(
                "DXY contribution uses the supplied rolling gold correlation"
            )
        elif context.dxy_change_pct is not None:
            missing.append("dxy_gold_corr_60d_material")
        else:
            missing.append("dxy_change_pct")
        if (
            context.real_yield_change_bps is not None
            and context.real_yield_gold_corr_60d is not None
            and abs(context.real_yield_gold_corr_60d) >= 0.20
        ):
            macro_parts.append(max(
                -30, min(
                    30,
                    context.real_yield_change_bps
                    * context.real_yield_gold_corr_60d
                    * 1.5,
                )
            ))
            reasons.append(
                "Real-yield contribution uses the supplied rolling gold correlation"
            )
        elif context.real_yield_change_bps is not None:
            missing.append("real_yield_gold_corr_60d_material")
        else:
            missing.append("real_yield_change_bps")
        if context.futures_volume_ratio is not None:
            if context.futures_volume_ratio >= 1.8:
                warnings.append("Futures activity is unusually elevated")
        else:
            missing.append("futures_volume_ratio")
        if context.cot_managed_money_percentile is not None:
            crowded = context.cot_managed_money_percentile
            if crowded >= 90:
                warnings.append("Managed-money positioning is crowded long")
            elif crowded <= 10:
                warnings.append("Managed-money positioning is crowded short")
        else:
            missing.append("cot_managed_money_percentile")
        if context.options_iv_rank_pct is not None and context.options_iv_rank_pct >= 80:
            warnings.append("Options implied-volatility rank is elevated")
    macro = sum(macro_parts) / len(macro_parts) if macro_parts else None
    composite = technical if macro is None else technical * 0.72 + macro * 0.28
    bias = "BULLISH" if composite >= 18 else (
        "BEARISH" if composite <= -18 else "MIXED"
    )
    quality_fields = 0 if context is None else sum(
        value is not None for value in (
            context.dxy_change_pct,
            context.us10y_change_bps,
            context.real_yield_change_bps,
            context.futures_volume_ratio,
            context.cot_managed_money_percentile,
            context.options_iv_rank_pct,
            context.put_call_oi_ratio,
            context.dxy_gold_corr_60d,
            context.real_yield_gold_corr_60d,
        )
    )
    quality = round(quality_fields / 9 * 100, 1)
    risk = "HIGH" if len(warnings) >= 2 else "ELEVATED" if warnings else "NORMAL"
    posture = (
        "Wait for risk and directional conflict to clear"
        if risk == "HIGH"
        else f"Favor only confirmed {bias.lower()} scenarios"
        if bias != "MIXED"
        else "Remain selective; cross-layer direction is mixed"
    )
    confidence = min(95.0, abs(composite) * 0.65 + quality * 0.25)
    return GoldIntelligence(
        generated_utc=datetime.now(timezone.utc).isoformat(),
        bias=bias,
        confidence=round(confidence, 1),
        risk_state=risk,
        data_quality=quality,
        technical_score=round(technical, 1),
        macro_score=round(macro, 1) if macro is not None else None,
        posture=posture,
        reasons=reasons,
        warnings=warnings + context_warnings,
        missing_inputs=missing,
        context=context.to_dict() if context else {},
        context_status=context_status,
        evaluated_utc=now.isoformat(),
        note=(
            "Advisory evidence strength, not win probability. Macro direction "
            "requires supplied rolling correlations; MT5 and broker controls "
            "remain authoritative."
        ),
    )


def save_gold_intelligence(packet, path="data/latest_gold_intelligence.json"):
    atomic_write_json(path, packet.to_dict())