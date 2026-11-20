"""Comprehensive closed-candle feature extraction and logic audit."""

from __future__ import annotations

from dataclasses import dataclass, asdict
import math
from datetime import datetime
import numpy as np
import pandas as pd
from research_statistics import finite_number


@dataclass(frozen=True)
class CandleEvaluation:
    name: str
    matched: bool
    score: float
    reason: str

    def to_dict(self):
        return asdict(self)


def candle_features(row) -> dict:
    def scalar(value):
        if isinstance(value, (datetime, pd.Timedelta, np.datetime64,
                              np.timedelta64, np.ndarray, complex,
                              np.complexfloating, list, tuple, dict)):
            raise ValueError("Candle prices must be real numeric scalars")
        return finite_number(value, "Candle price")
    try:
        o, h, l, c = (scalar(row[key]) for key in ("Open", "High", "Low", "Close"))
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Candle requires finite real scalar Open, High, Low, Close") from exc
    if not all(math.isfinite(value) and value > 0 for value in (o, h, l, c)):
        raise ValueError("Candle prices must be finite and positive")
    if h < max(o, l, c) or l > min(o, h, c):
        raise ValueError("Candle contains invalid high/low geometry")
    rng = h - l
    body = abs(c - o)
    upper = h - max(o, c)
    lower = min(o, c) - l
    return {
        "open": o, "high": h, "low": l, "close": c,
        "range": rng, "body": body,
        "body_pct": body / rng if rng else 0.0,
        "upper_wick": upper, "lower_wick": lower,
        "upper_pct": upper / rng if rng else 0.0,
        "lower_pct": lower / rng if rng else 0.0,
        "bullish": c > o, "bearish": c < o,
    }


def evaluate_candle_logics(df) -> list[CandleEvaluation]:
    """Evaluate every supported candle rule, recording matches and failures."""
    # Local rules consume at most six rows. Capture their validated numeric
    # features once, including the older trend endpoints. Index freshness and
    # broker candle finality remain the responsibility of the caller.
    if df is None:
        return []
    if not isinstance(df, pd.DataFrame):
        raise ValueError("Candle logic requires a DataFrame")
    if len(df) == 0:
        return []
    names = ("Open", "High", "Low", "Close")
    if df.columns.has_duplicates or not set(names).issubset(df.columns):
        raise ValueError("Candle logic requires unique OHLC columns")
    tail = df.loc[:, list(names)].tail(6).copy(deep=True)
    captured = [candle_features(dict(zip(names, values)))
                for values in tail.itertuples(index=False, name=None)]
    f = captured[-1]
    prev = captured[-2] if len(captured) >= 2 else None
    prev2 = captured[-3] if len(captured) >= 3 else None
    recent = captured[:-1]
    trend = recent[-1]["close"] - recent[0]["close"] if len(recent) >= 2 else 0.0

    def wick_ratio(wick):
        # A zero body has no finite wick/body ratio. Do not fabricate epsilon
        # evidence or emit Infinity in a persisted reason string.
        if not f["body"]:
            return "undefined (zero body)"
        ratio = wick / f["body"]
        return f"{ratio:.2f}" if math.isfinite(ratio) else "outside finite range"

    out = []
    def add(name, matched, score, reason):
        out.append(CandleEvaluation(name, bool(matched), float(score), reason))

    add("Doji", f["body_pct"] <= 0.10, 0.55,
        f"body/range={f['body_pct']:.3f}")
    add("Spinning Top", f["body_pct"] <= 0.30 and f["upper_pct"] >= 0.20
        and f["lower_pct"] >= 0.20, 0.55,
        f"body={f['body_pct']:.2f}, upper={f['upper_pct']:.2f}, lower={f['lower_pct']:.2f}")
    add("Bullish Marubozu", f["bullish"] and f["body_pct"] >= 0.85, 0.70,
        f"bull={f['bullish']}, body/range={f['body_pct']:.2f}")
    add("Bearish Marubozu", f["bearish"] and f["body_pct"] >= 0.85, 0.70,
        f"bear={f['bearish']}, body/range={f['body_pct']:.2f}")
    add("Dragonfly Doji", f["body_pct"] <= 0.10 and f["lower_pct"] >= 0.60
        and f["upper_pct"] <= 0.10, 0.68,
        f"lower={f['lower_pct']:.2f}, upper={f['upper_pct']:.2f}")
    add("Gravestone Doji", f["body_pct"] <= 0.10 and f["upper_pct"] >= 0.60
        and f["lower_pct"] <= 0.10, 0.68,
        f"upper={f['upper_pct']:.2f}, lower={f['lower_pct']:.2f}")
    lower_rejection = f["lower_wick"] > 0 and f["lower_pct"] >= 2 * f["body_pct"] and f["upper_pct"] <= 0.20
    upper_rejection = f["upper_wick"] > 0 and f["upper_pct"] >= 2 * f["body_pct"] and f["lower_pct"] <= 0.20
    add("Hammer", lower_rejection and trend < 0, 0.70,
        f"lower/body={wick_ratio(f['lower_wick'])}, prior_trend={trend:.4f}")
    add("Hanging Man", lower_rejection and trend > 0, 0.62,
        f"lower/body={wick_ratio(f['lower_wick'])}, prior_trend={trend:.4f}")
    add("Shooting Star", upper_rejection and trend > 0, 0.70,
        f"upper/body={wick_ratio(f['upper_wick'])}, prior_trend={trend:.4f}")
    add("Inverted Hammer", upper_rejection and trend < 0, 0.62,
        f"upper/body={wick_ratio(f['upper_wick'])}, prior_trend={trend:.4f}")
    add("Bullish Pin Bar", f["lower_pct"] >= 0.60 and f["range"] > 0 and
        (f["close"] - f["low"]) / f["range"] > 0.65, 0.66,
        f"lower={f['lower_pct']:.2f}, close_position={((f['close']-f['low'])/f['range'] if f['range'] else 0.0):.2f}")
    add("Bearish Pin Bar", f["upper_pct"] >= 0.60 and f["range"] > 0 and
        (f["close"] - f["low"]) / f["range"] < 0.35, 0.66,
        f"upper={f['upper_pct']:.2f}, close_position={((f['close']-f['low'])/f['range'] if f['range'] else 0.0):.2f}")
    add("Long-Legged Doji", f["body_pct"] <= 0.10
        and f["upper_pct"] >= 0.35 and f["lower_pct"] >= 0.35, 0.58,
        f"body={f['body_pct']:.2f}, upper={f['upper_pct']:.2f}, lower={f['lower_pct']:.2f}")
    add("Four-Price Doji", f["range"] <= 1e-10, 0.40,
        f"range={f['range']:.10f}")
    add("Bullish Belt Hold", f["bullish"] and f["body_pct"] >= 0.70
        and f["lower_pct"] <= 0.05, 0.64,
        f"body={f['body_pct']:.2f}, lower={f['lower_pct']:.2f}")
    add("Bearish Belt Hold", f["bearish"] and f["body_pct"] >= 0.70
        and f["upper_pct"] <= 0.05, 0.64,
        f"body={f['body_pct']:.2f}, upper={f['upper_pct']:.2f}")

    if prev:
        add("Bullish Engulfing", prev["bearish"] and f["bullish"]
            and f["open"] <= prev["close"] and f["close"] >= prev["open"], 0.72,
            "current bullish body contains previous bearish body")
        add("Bearish Engulfing", prev["bullish"] and f["bearish"]
            and f["open"] >= prev["close"] and f["close"] <= prev["open"], 0.72,
            "current bearish body contains previous bullish body")
        add("Inside Bar", f["high"] < prev["high"] and f["low"] > prev["low"], 0.58,
            "current range is inside previous range")
        add("Outside Bar", f["high"] > prev["high"] and f["low"] < prev["low"], 0.62,
            "current range contains previous range")
        midpoint = min(prev["open"], prev["close"]) + abs(prev["open"] - prev["close"]) / 2
        add("Piercing Line", prev["bearish"] and f["bullish"]
            and f["open"] <= prev["close"] and midpoint < f["close"] < prev["open"], 0.66,
            f"previous body midpoint={midpoint:.5f}")
        add("Dark Cloud Cover", prev["bullish"] and f["bearish"]
            and f["open"] >= prev["close"] and prev["open"] < f["close"] < midpoint, 0.66,
            f"previous body midpoint={midpoint:.5f}")
        add("Tweezer Bottom", prev["bearish"] and f["bullish"]
            and abs(f["low"] - prev["low"]) <= 0.10 * max(f["range"], prev["range"]), 0.62,
            f"low distance={abs(f['low']-prev['low']):.5f}")
        add("Tweezer Top", prev["bullish"] and f["bearish"]
            and abs(f["high"] - prev["high"]) <= 0.10 * max(f["range"], prev["range"]), 0.62,
            f"high distance={abs(f['high']-prev['high']):.5f}")
        inside_body = (
            max(f["open"], f["close"]) < max(prev["open"], prev["close"])
            and min(f["open"], f["close"]) > min(prev["open"], prev["close"])
        )
        add("Bullish Harami", prev["bearish"] and f["bullish"] and inside_body, 0.63,
            "small bullish body contained by prior bearish body")
        add("Bearish Harami", prev["bullish"] and f["bearish"] and inside_body, 0.63,
            "small bearish body contained by prior bullish body")
        add("Bullish Harami Cross", prev["bearish"] and inside_body
            and f["body_pct"] <= 0.10, 0.67,
            "doji contained by prior bearish body")
        add("Bearish Harami Cross", prev["bullish"] and inside_body
            and f["body_pct"] <= 0.10, 0.67,
            "doji contained by prior bullish body")
        add("Bullish Kicking", prev["bearish"] and prev["body_pct"] >= 0.80
            and f["bullish"] and f["body_pct"] >= 0.80
            and f["open"] > prev["open"], 0.72,
            "opposing marubozu-style candles with bullish displacement")
        add("Bearish Kicking", prev["bullish"] and prev["body_pct"] >= 0.80
            and f["bearish"] and f["body_pct"] >= 0.80
            and f["open"] < prev["open"], 0.72,
            "opposing marubozu-style candles with bearish displacement")
    else:
        for name in ("Bullish Engulfing", "Bearish Engulfing", "Inside Bar",
                     "Outside Bar", "Piercing Line", "Dark Cloud Cover",
                     "Tweezer Bottom", "Tweezer Top", "Bullish Harami",
                     "Bearish Harami", "Bullish Harami Cross",
                     "Bearish Harami Cross", "Bullish Kicking",
                     "Bearish Kicking"):
            add(name, False, 0.0, "requires previous candle")

    if prev and prev2:
        add("Morning Star", prev2["bearish"] and prev["body_pct"] <= 0.35
            and f["bullish"] and f["close"] > (min(prev2["open"], prev2["close"]) + abs(prev2["open"] - prev2["close"]) / 2),
            0.74, "bear candle, small middle candle, bullish recovery")
        add("Evening Star", prev2["bullish"] and prev["body_pct"] <= 0.35
            and f["bearish"] and f["close"] < (min(prev2["open"], prev2["close"]) + abs(prev2["open"] - prev2["close"]) / 2),
            0.74, "bull candle, small middle candle, bearish reversal")
        three = captured[-3:]
        add("Three White Soldiers", all(x["bullish"] and x["body_pct"] >= 0.50 for x in three)
            and three[0]["close"] < three[1]["close"] < three[2]["close"], 0.76,
            "three strong bullish candles with rising closes")
        add("Three Black Crows", all(x["bearish"] and x["body_pct"] >= 0.50 for x in three)
            and three[0]["close"] > three[1]["close"] > three[2]["close"], 0.76,
            "three strong bearish candles with falling closes")
        bullish_engulf = (
            prev2["bearish"] and prev["bullish"]
            and prev["open"] <= prev2["close"] and prev["close"] >= prev2["open"]
        )
        bearish_engulf = (
            prev2["bullish"] and prev["bearish"]
            and prev["open"] >= prev2["close"] and prev["close"] <= prev2["open"]
        )
        add("Three Inside Up", prev2["bearish"]
            and max(prev["open"], prev["close"]) < max(prev2["open"], prev2["close"])
            and min(prev["open"], prev["close"]) > min(prev2["open"], prev2["close"])
            and f["bullish"] and f["close"] > prev2["open"], 0.71,
            "bullish confirmation after bullish harami")
        add("Three Inside Down", prev2["bullish"]
            and max(prev["open"], prev["close"]) < max(prev2["open"], prev2["close"])
            and min(prev["open"], prev["close"]) > min(prev2["open"], prev2["close"])
            and f["bearish"] and f["close"] < prev2["open"], 0.71,
            "bearish confirmation after bearish harami")
        add("Three Outside Up", bullish_engulf and f["bullish"]
            and f["close"] > prev["close"], 0.73,
            "bullish follow-through after bullish engulfing")
        add("Three Outside Down", bearish_engulf and f["bearish"]
            and f["close"] < prev["close"], 0.73,
            "bearish follow-through after bearish engulfing")
    else:
        for name in ("Morning Star", "Evening Star", "Three White Soldiers",
                     "Three Black Crows", "Three Inside Up",
                     "Three Inside Down", "Three Outside Up",
                     "Three Outside Down"):
            add(name, False, 0.0, "requires three candles")
    if len(df) >= 5:
        five = captured[-5:]
        middle_inside_bull = all(
            five[0]["low"] < x["low"] < x["high"] < five[0]["high"]
            for x in five[1:4]
        )
        middle_inside_bear = all(
            five[0]["low"] < x["low"] < x["high"] < five[0]["high"]
            for x in five[1:4]
        )
        add("Rising Three Methods", five[0]["bullish"]
            and five[0]["body_pct"] >= 0.60 and middle_inside_bull
            and sum(x["bearish"] for x in five[1:4]) >= 2
            and five[4]["bullish"] and five[4]["close"] > five[0]["high"], 0.75,
            "strong up candle, contained pullback, bullish continuation")
        add("Falling Three Methods", five[0]["bearish"]
            and five[0]["body_pct"] >= 0.60 and middle_inside_bear
            and sum(x["bullish"] for x in five[1:4]) >= 2
            and five[4]["bearish"] and five[4]["close"] < five[0]["low"], 0.75,
            "strong down candle, contained bounce, bearish continuation")
    else:
        add("Rising Three Methods", False, 0.0, "requires five candles")
        add("Falling Three Methods", False, 0.0, "requires five candles")
    return out