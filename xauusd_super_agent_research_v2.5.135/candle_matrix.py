"""Closed-candle analysis across all configured XAUUSD timeframes.

The matrix is deliberately deterministic and uses only completed bars. It is a
confirmation/risk gate, not a claim that candle patterns predict profit.
"""
from __future__ import annotations
from indicator_math import ema_series

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
import json
import math
import copy
from collections.abc import Mapping
from research_statistics import finite_number
import numpy as np

import pandas as pd

from research_inputs import owned_candles
from candle_logic import candle_features, evaluate_candle_logics
from research_geometry import range_position as measured_range_position
from app_paths import atomic_write_json
from operational_log import warn_rate_limited


TIMEFRAME_WEIGHTS = {
    "M1": 0.35, "M5": 0.55, "M15": 0.85, "M30": 1.0,
    "H1": 1.35, "H4": 1.8, "D1": 2.3, "W1": 2.7,
}

BULLISH_PATTERNS = {
    "Bullish Marubozu", "Dragonfly Doji", "Hammer", "Bullish Pin Bar",
    "Bullish Belt Hold", "Bullish Engulfing", "Piercing Line",
    "Tweezer Bottom", "Bullish Harami", "Bullish Harami Cross",
    "Bullish Kicking", "Morning Star", "Three White Soldiers",
    "Three Inside Up", "Three Outside Up", "Rising Three Methods",
}
BEARISH_PATTERNS = {
    "Bearish Marubozu", "Gravestone Doji", "Hanging Man", "Shooting Star",
    "Bearish Pin Bar", "Bearish Belt Hold", "Bearish Engulfing",
    "Dark Cloud Cover", "Tweezer Top", "Bearish Harami",
    "Bearish Harami Cross", "Bearish Kicking", "Evening Star",
    "Three Black Crows", "Three Inside Down", "Three Outside Down",
    "Falling Three Methods",
}


def _clamp(value, low, high):
    return max(low, min(high, value))


def _finite(value):
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError):
        return None


@dataclass(frozen=True)
class CandleMatrix:
    generated_utc: str
    required_timeframes: list[str]
    available_timeframes: list[str]
    coverage_pct: float
    consensus_bias: str
    consensus_score: float
    alignment_pct: float
    conflict: bool
    frames: dict
    summary: list[str]

    def to_dict(self):
        return asdict(self)


def _timeframes(value, *, defaults=False):
    if value is None and defaults:return list(TIMEFRAME_WEIGHTS)
    if not isinstance(value,(list,tuple)) or not value:
        raise ValueError('required_timeframes must be a nonempty list/tuple')
    result=list(value)
    if any(not isinstance(tf,str) or tf not in TIMEFRAME_WEIGHTS for tf in result):
        raise ValueError('Unsupported candle timeframe')
    if len(result)!=len(set(result)):raise ValueError('required_timeframes must not contain duplicates')
    return result


def _owned_candles(df,timeframe):
    return owned_candles(df,timeframe,TIMEFRAME_WEIGHTS)


def _bias(score):
    return 'BULLISH' if score>=15 else 'BEARISH' if score<=-15 else 'NEUTRAL'


def _matrix_number(value,label):
    if isinstance(value,(datetime,pd.Timedelta,np.datetime64,np.timedelta64,np.ndarray,complex,np.complexfloating,list,tuple,dict)):
        raise ValueError(label+' must be a real numeric scalar')
    return finite_number(value,label)


def _frame_snapshot(frames):
    if not isinstance(frames,Mapping):raise ValueError('Candle matrix frames must be a mapping')
    result=copy.deepcopy(dict(frames))
    for tf,row in result.items():
        if not isinstance(tf,str) or tf not in TIMEFRAME_WEIGHTS:raise ValueError('Unsupported candle timeframe')
        if not isinstance(row,Mapping) or 'score' not in row:raise ValueError('Candle frame requires a score')
        row=dict(row);score=_matrix_number(row['score'],'Candle score')
        if not -100<=score<=100:raise ValueError('Candle score must be between -100 and 100')
        if 'timeframe' in row and row['timeframe']!=tf:raise ValueError('Candle frame/timeframe mismatch')
        if 'bias' in row and row['bias']!=_bias(score):raise ValueError('Candle score/bias mismatch')
        row['score']=score;result[tf]=row
    return result


def _aggregate(frames,required):
    if not set(frames).issubset(required):raise ValueError('Candle frames must be required timeframes')
    coverage=len(frames)/len(required)*100
    weighted=[(row['score'],TIMEFRAME_WEIGHTS[tf]) for tf,row in frames.items()]
    consensus=sum(score*weight for score,weight in weighted)/sum(weight for _,weight in weighted) if weighted else 0.0
    active=[1 if row['score']>=15 else -1 for row in frames.values() if abs(row['score'])>=15]
    alignment=abs(sum(active))/len(active)*100 if active else 0.0
    return coverage,consensus,_bias(consensus),alignment,1 in active and -1 in active


def _gate_snapshot(matrix):
    """Consumed-field validation; minimal adapters still supply trusted coverage."""
    try:
        coverage=_matrix_number(matrix.coverage_pct,'Candle coverage')
        consensus=_matrix_number(matrix.consensus_score,'Candle consensus')
        frames=_frame_snapshot(matrix.frames)
    except AttributeError as exc:raise ValueError('Candle matrix requires coverage, consensus and frames') from exc
    if not 0<=coverage<=100:raise ValueError('Candle coverage must be between 0 and 100')
    if not -100<=consensus<=100:raise ValueError('Candle consensus must be between -100 and 100')
    if hasattr(matrix,'required_timeframes'):
        required=_timeframes(copy.deepcopy(matrix.required_timeframes))
        expected_coverage,expected_consensus,bias,alignment,conflict=_aggregate(frames,required)
        if not math.isclose(coverage,expected_coverage,rel_tol=1e-12,abs_tol=1e-9):raise ValueError('Candle coverage disagrees with frame counts')
        if not math.isclose(consensus,expected_consensus,rel_tol=1e-12,abs_tol=1e-9):raise ValueError('Candle consensus disagrees with frame scores')
        for key,expected in [('alignment_pct',alignment)]:
            if hasattr(matrix,key) and not math.isclose(_matrix_number(getattr(matrix,key),key),expected,rel_tol=1e-12,abs_tol=1e-9):raise ValueError('Candle alignment disagrees with frame scores')
        if hasattr(matrix,'conflict') and (type(matrix.conflict) is not bool or matrix.conflict!=conflict):raise ValueError('Candle conflict disagrees with frame scores')
        coverage,consensus=expected_coverage,expected_consensus
    if hasattr(matrix,'available_timeframes'):
        available=copy.deepcopy(matrix.available_timeframes)
        if not isinstance(available,(list,tuple)) or any(not isinstance(tf,str) or tf not in TIMEFRAME_WEIGHTS for tf in available) or len(available)!=len(set(available)) or set(available)!=set(frames):raise ValueError('Candle available timeframes disagree with frames')
    if hasattr(matrix,'consensus_bias') and matrix.consensus_bias!=_bias(consensus):raise ValueError('Candle consensus/bias mismatch')
    return coverage,consensus,frames


def analyze_timeframe(df, timeframe):
    numeric=_owned_candles(df,timeframe)
    if numeric is None or len(numeric)<55:return None
    df=numeric
    close = numeric["Close"]
    high = numeric["High"]
    low = numeric["Low"]
    features = candle_features(df.iloc[-1])
    ema20 = finite_number(ema_series(close,20).iloc[-1],"Candle EMA20")
    ema50 = finite_number(ema_series(close,50).iloc[-1],"Candle EMA50")
    if ema20<=0 or ema50<=0:raise ValueError("Candle EMA arithmetic underflow")
    previous_close = close.shift()
    tr = pd.concat(
        [high-low, (high-previous_close).abs(), (low-previous_close).abs()],
        axis=1,
    ).max(axis=1)
    atr = finite_number(tr.rolling(14).mean().iloc[-1],"Candle ATR")
    price = float(close.iloc[-1])
    recent_high = float(high.iloc[-21:-1].max())
    recent_low = float(low.iloc[-21:-1].min())
    range_position = measured_range_position(price, recent_low, recent_high)

    body_direction = 1 if features["bullish"] else -1 if features["bearish"] else 0
    body_score = body_direction * features["body_pct"] * 22
    wick_score = (features["lower_pct"]-features["upper_pct"]) * 22
    trend_gap = (ema20/ema50-1)*10000 if ema50 else 0
    trend_score = _clamp(trend_gap/7, -30, 30)
    return3 = (price/float(close.iloc[-4])-1)*100 if len(close) >= 4 else 0
    momentum_score = _clamp(return3*8, -18, 18)

    evaluations = evaluate_candle_logics(df)
    matched = [item.name for item in evaluations if item.matched]
    bull_pattern = sum(item.score for item in evaluations if item.matched and item.name in BULLISH_PATTERNS)
    bear_pattern = sum(item.score for item in evaluations if item.matched and item.name in BEARISH_PATTERNS)
    pattern_score = _clamp((bull_pattern-bear_pattern)*18, -30, 30)
    score = _clamp(body_score+wick_score+trend_score+momentum_score+pattern_score, -100, 100)
    bias = "BULLISH" if score >= 15 else "BEARISH" if score <= -15 else "NEUTRAL"

    result={
        "timeframe": timeframe,
        "closed_candle_time": str(df.index[-1]),
        "bias": bias,
        "score": score,
        "trend": "UP" if ema20 > ema50 else "DOWN" if ema20 < ema50 else "FLAT",
        "open": features["open"],
        "high": features["high"],
        "low": features["low"],
        "close": features["close"],
        "body_pct": round(features["body_pct"]*100, 1),
        "upper_wick_pct": round(features["upper_pct"]*100, 1),
        "lower_wick_pct": round(features["lower_pct"]*100, 1),
        "atr": atr,
        "atr_pct": round(atr/price*100, 3) if price else None,
        "range_position_pct": round(range_position*100, 1),
        "ema20": ema20,
        "ema50": ema50,
        "matched_patterns": matched[:8],
        "components": {
            "body": round(body_score, 1),
            "wick": round(wick_score, 1),
            "trend": round(trend_score, 1),
            "momentum": round(momentum_score, 1),
            "patterns": round(pattern_score, 1),
        },
    }
    try:json.dumps(result,allow_nan=False)
    except (ValueError,TypeError) as exc:raise ValueError('Candle matrix row contains invalid arithmetic') from exc
    return result


def build_candle_matrix(df_map, required_timeframes=None):
    required=_timeframes(required_timeframes,defaults=True)
    if df_map is None:df_map={}
    if not isinstance(df_map,Mapping):raise ValueError('Candle input batch must be a mapping')
    provided=dict(df_map)
    if any(not isinstance(tf,str) or tf not in TIMEFRAME_WEIGHTS for tf in provided):raise ValueError('Unsupported candle timeframe')
    captured={tf:_owned_candles(provided.get(tf),tf) for tf in required}
    frames={}
    for timeframe,df in captured.items():
        analysis=analyze_timeframe(df,timeframe)
        if analysis:frames[timeframe]=analysis
    frames=_frame_snapshot(frames)
    coverage,consensus,bias,alignment,conflict=_aggregate(frames,required)
    summary = [
        f"{len(frames)}/{len(required)} required timeframes have complete closed-candle analysis",
        f"Weighted candle consensus is {bias.lower()} ({consensus:+.1f})",
    ]
    if conflict:
        summary.append("Bullish and bearish candle evidence conflicts across timeframes")
    if coverage < 70:
        summary.append("Coverage is below the confirmation threshold; new trade alerts are blocked")
    return CandleMatrix(
        datetime.now(timezone.utc).isoformat(), required, list(frames),
        coverage, bias, consensus, alignment,
        conflict, frames, summary,
    )


def candle_gate(matrix, side, signal_timeframe=None):
    """Return (allowed, reason); only strong opposing evidence blocks a setup."""
    if not isinstance(side,str):raise ValueError("side must be BUY/LONG/BULLISH or SELL/SHORT/BEARISH")
    normalized_side = side.strip().upper()
    if normalized_side in {"BUY", "BULLISH", "LONG"}:
        direction = 1
    elif normalized_side in {"SELL", "BEARISH", "SHORT"}:
        direction = -1
    else:
        raise ValueError("side must be BUY/LONG/BULLISH or SELL/SHORT/BEARISH")
    if signal_timeframe is not None and (not isinstance(signal_timeframe,str) or signal_timeframe not in TIMEFRAME_WEIGHTS):raise ValueError("Unsupported candle signal timeframe")
    coverage,consensus,frames=_gate_snapshot(matrix)
    if coverage < 70:
        return False, f"candle coverage {coverage:.0f}% is below 70%"
    for tf in ("W1", "D1", "H4"):
        row = frames.get(tf)
        if row and direction*row["score"] <= -18:
            return False, f"{tf} closed-candle structure strongly opposes {side}"
    if direction*consensus <= -28:
        return False, f"all-timeframe candle consensus opposes {side}"
    local = frames.get(signal_timeframe)
    if local and direction*local["score"] <= -55:
        return False, f"{signal_timeframe} trigger candle strongly opposes {side}"
    return True, "multi-timeframe closed-candle gate passed"


def save_candle_matrix(matrix, path="data/latest_candle_matrix.json"):
    try:
        atomic_write_json(path, matrix.to_dict())
    except OSError as exc:
        warn_rate_limited(
            "save_candle_matrix",
            f"Candle-matrix persistence degraded: {exc}",
        )