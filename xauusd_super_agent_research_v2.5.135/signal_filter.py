"""
signal_filter.py — Advanced Signal Filter & Confidence Recalibrator
====================================================================
DROP-IN upgrade for xauusd_scanner.

KEY IMPROVEMENTS:
  1. HTF Bias Gate    — M1/M5/M15 signals blocked if H1+H4 disagree
  2. Confidence Recal — Points-based system replacing arbitrary scores
  3. Session Timing   — Killzone bonus and M1/M5 outside-window penalty
  4. Dynamic SL       — ATR multiplier adapts to current regime
  5. Signal Dedup     — One signal per direction per TF per 15 min
  6. Quality Score    — A/B/C grade replaces raw % confidence

Usage in scanner.py — replace the filtering block with:
    from signal_filter import SignalFilter
    sf = SignalFilter()
    # In scan loop, after getting all timeframe data:
    filtered, bias, regime, kz_active, kz_name = sf.process(scan_results, htf_data)
"""

import numpy as np
import pandas as pd
from datetime import datetime, timezone, timedelta
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo
import threading
import copy
import math
from ledger_identity import utc_stamp
from research_statistics import finite_number, integer, finite_sum
from indicator_math import adx_components, rsi_from_averages, ema_series
from research_geometry import range_position

UTC = timezone.utc
PKT = timezone(timedelta(hours=5), "PKT")


# ─────────────────────────────────────────────────────────────────
#  REGIME DETECTOR  (standalone, no MT5 dependency)
# ─────────────────────────────────────────────────────────────────

def _indicator_frame(df, minimum=1):
    """Owned finite OHLC in chronological UTC; not cadence/finality attestation."""
    required = ('Open', 'High', 'Low', 'Close')
    if not isinstance(df, pd.DataFrame) or df.columns.has_duplicates or not set(required).issubset(df.columns):
        raise ValueError('Indicator data requires unique OHLC columns')
    if len(df) < minimum:raise ValueError(f'Indicator data requires at least {minimum} bars')
    if not isinstance(df.index, pd.DatetimeIndex) or df.index.tz is None or df.index.hasnans or df.index.has_duplicates or not df.index.is_monotonic_increasing:
        raise ValueError('Indicator index must be aware, finite, unique and chronological')
    values = {}
    for key in required:
        column = df[key]
        if column.dtype.kind in ('i', 'u', 'f'):
            numeric = column.to_numpy(dtype=float, copy=True)
        else:
            numeric = np.asarray([_scoring_number(value, key) for value in column], dtype=float)
        if not np.isfinite(numeric).all() or (numeric <= 0).any():
            raise ValueError('Indicator OHLC must be finite and positive')
        values[key] = numeric
    o,h,l,c = (values[key] for key in required)
    if ((h < l) | (h < np.maximum(o,c)) | (l > np.minimum(o,c))).any():
        raise ValueError('Invalid indicator OHLC geometry')
    return pd.DataFrame(values, index=df.index.copy().tz_convert('UTC'))


def compute_regime(df: pd.DataFrame) -> dict:
    """Finite legacy SMA-ADX regime evidence; thresholds/EMA seeding unchanged."""
    df = _indicator_frame(df, 28)
    c,h,l = df['Close'],df['High'],df['Low']
    parts = adx_components(h,l,c,14)
    atr14 = finite_number(parts['atr'].iloc[-1], 'ATR14')
    atr50 = finite_number(parts['tr'].rolling(min(50,len(df)//2)).mean().iloc[-1], 'ATR baseline')
    if atr50 == 0:
        if atr14 != 0:raise ValueError('Zero ATR baseline with positive recent ATR')
        atr_ratio = 0.0
    else:
        atr_ratio = finite_number(atr14/atr50, 'ATR ratio')
    adx = finite_number(parts['adx'].iloc[-1], 'ADX')
    dip = finite_number(parts['dip'].iloc[-1], 'Positive DI')
    din = finite_number(parts['din'].iloc[-1], 'Negative DI')
    e21 = finite_number(ema_series(c,21).iloc[-1], 'EMA21')
    e50 = finite_number(ema_series(c,50).iloc[-1], 'EMA50')
    e200 = finite_number(ema_series(c,200).iloc[-1], 'EMA200')
    cur = float(c.iloc[-1])
    if atr_ratio > 1.55:
        name,sl_mult,tp_mult = 'VOLATILE',2.2,4.0
    elif adx > 27 and e21 > e50 > e200 and cur > e21:
        name,sl_mult,tp_mult = 'TRENDING_UP',1.4,3.5
    elif adx > 27 and e21 < e50 < e200 and cur < e21:
        name,sl_mult,tp_mult = 'TRENDING_DOWN',1.4,3.5
    elif adx < 20:
        name,sl_mult,tp_mult = 'RANGING',1.0,2.0
    else:
        name,sl_mult,tp_mult = 'NEUTRAL',1.5,3.0
    return {'name':name,'atr':atr14,'atr_ratio':atr_ratio,'adx':adx,
            'sl_mult':sl_mult,'tp_mult':tp_mult,
            'ema':{'e21':e21,'e50':e50,'e200':e200,'cur':cur},'dip':dip,'din':din}


# ─────────────────────────────────────────────────────────────────
#  HTF BIAS  (Higher Timeframe Directional Bias)
# ─────────────────────────────────────────────────────────────────

def compute_htf_bias(df_h1: pd.DataFrame, df_h4: Optional[pd.DataFrame] = None) -> dict:
    """
    Computes the higher-timeframe directional bias.
    Returns: {"bias": "BULL"/"BEAR"/"NEUTRAL", "strength": 0-10, "reasons": [...]}
    """
    df_h1 = None if df_h1 is None else _indicator_frame(df_h1)
    df_h4 = None if df_h4 is None else _indicator_frame(df_h4)
    bull = 0; bear = 0; reasons = []; evaluated = False

    def _check_tf(df, label, weight=1):
        nonlocal bull, bear, evaluated
        if df is None or len(df) < 50:
            return
        evaluated = True
        c = df["Close"]
        e21  = finite_number(ema_series(c,21).iloc[-1], "HTF EMA21")
        e50  = finite_number(ema_series(c,50).iloc[-1], "HTF EMA50")
        e200 = finite_number(ema_series(c,200).iloc[-1], "HTF EMA200")
        cur  = float(c.iloc[-1])

        # EMA stack
        if cur > e21 > e50 > e200:
            bull += 3 * weight; reasons.append(f"{label}: EMA full bull stack")
        elif cur < e21 < e50 < e200:
            bear += 3 * weight; reasons.append(f"{label}: EMA full bear stack")
        elif cur > e50 > e200:
            bull += 2 * weight; reasons.append(f"{label}: Price above EMA50/200")
        elif cur < e50 < e200:
            bear += 2 * weight; reasons.append(f"{label}: Price below EMA50/200")

        # RSI
        delta = c.diff()
        gain = delta.clip(lower=0).rolling(14).mean()
        loss = (-delta.clip(upper=0)).rolling(14).mean()
        rsi_s = rsi_from_averages(gain, loss)
        rsi = finite_number(rsi_s.iloc[-1], 'HTF RSI')
        # Bias uses RSI as momentum. Mean-reversion belongs in the separately
        # gated range playbook, not in this trend direction score.
        if rsi > 55:
            bull += 1 * weight; reasons.append(f"{label}: RSI {rsi:.0f} bullish momentum")
        elif rsi < 45:
            bear += 1 * weight; reasons.append(f"{label}: RSI {rsi:.0f} bearish momentum")

        # Last 3 candles
        recent_bull = sum(1 for i in range(-3, 0) if float(c.iloc[i]) > float(df["Open"].iloc[i]))
        if recent_bull >= 3:
            bull += 1 * weight; reasons.append(f"{label}: 3 consecutive bull candles")
        elif all(float(c.iloc[i]) < float(df["Open"].iloc[i]) for i in range(-3,0)):
            bear += 1 * weight; reasons.append(f"{label}: 3 consecutive bear candles")

        # Swing structure
        h = df["High"].values; l = df["Low"].values
        n = len(df)
        if n >= 20:
            recent_h = max(h[-20:])
            recent_l = min(l[-20:])
            width = recent_h - recent_l
            position=range_position(cur,float(recent_l),float(recent_h))
            if position > 0.65:
                bull += 1 * weight
            elif position < 0.35:
                bear += 1 * weight

    _check_tf(df_h1, "H1", weight=1)
    if df_h4 is not None:
        _check_tf(df_h4, "H4", weight=2)  # H4 has double weight

    total = bull + bear
    if total == 0:
        return {"bias": "NEUTRAL", "strength": 0, "reasons": ["No directional evidence" if evaluated else "Insufficient data"], "bull": 0, "bear": 0}

    if bull > bear * 1.4:
        bias = "BULL"
    elif bear > bull * 1.4:
        bias = "BEAR"
    else:
        bias = "NEUTRAL"

    strength = min(10, round(abs(bull - bear) / max(1, total) * 15))
    return {"bias": bias, "strength": strength, "reasons": reasons, "bull": bull, "bear": bear}


# ─────────────────────────────────────────────────────────────────
#  KILLZONE CHECKER
# ─────────────────────────────────────────────────────────────────

# Legacy fixed-UTC reference only; in_killzone uses DST-aware local windows.
KILLZONES = {
    "London Open":  (7,  9),    # 07:00–09:00 UTC  → 12:00–14:00 PKT
    "NY Open":      (12, 14),   # 12:00–14:00 UTC  → 17:00–19:00 PKT
    "Asian Open":   (0,  2),    # 00:00–02:00 UTC  → 05:00–07:00 PKT (minor)
}

def in_killzone(dt: Optional[datetime] = None) -> Tuple[bool, str]:
    """Return DST-aware London/NY opens and the UTC Asian open."""
    moment = utc_stamp(datetime.now(UTC) if dt is None else dt, 'killzone evaluation time')
    london_hour = moment.astimezone(ZoneInfo("Europe/London")).hour
    ny_hour = moment.astimezone(ZoneInfo("America/New_York")).hour
    if 8 <= london_hour < 10:
        return True, "London Open"
    if 8 <= ny_hour < 10:
        return True, "NY Open"
    if 0 <= moment.hour < 2:
        return True, "Asian Open"
    return False, ""


def _scoring_number(value, label):
    """Normalize finite scalar evidence, without array/temporal/complex coercion."""
    if isinstance(value, (datetime, pd.Timestamp, pd.Timedelta, np.datetime64,
                          np.timedelta64, np.ndarray, complex, np.complexfloating,
                          list, tuple, dict)):
        raise ValueError(label + ' must be a real numeric scalar')
    return finite_number(value, label)


def _scoring_snapshot(pattern, expected_timeframe=None):
    """Detached candidate for arithmetic; caller objects remain untouched."""
    from patterns import Direction, PatternType, valid_pattern_geometry
    from data_manager import TIMEFRAME_MINUTES
    try:
        if type(pattern.timeframe) is not str or pattern.timeframe not in TIMEFRAME_MINUTES:
            raise ValueError('Unsupported signal timeframe')
        if expected_timeframe is not None and pattern.timeframe != expected_timeframe:
            raise ValueError('Signal/group timeframe mismatch')
        if not isinstance(pattern.name, str) or not pattern.name.strip():
            raise ValueError('Signal name must be nonempty text')
        if not isinstance(pattern.notes, str):raise ValueError('Signal notes must be text')
        if not isinstance(pattern.ptype, PatternType):raise ValueError('Unknown pattern type')
        if not isinstance(pattern.direction, Direction):raise ValueError('Unknown signal direction')
        result = copy.copy(pattern)
        for key in ('confidence', 'entry', 'stop_loss', 'take_profit'):
            setattr(result, key, _scoring_number(getattr(pattern, key), key))
        if not valid_pattern_geometry(result):raise ValueError('Invalid signal geometry or confidence')
        result.timestamp = utc_stamp(pattern.timestamp, 'signal timestamp')
        if not isinstance(pattern.key_levels, (list, tuple)):
            raise ValueError('Signal key levels must be a sequence')
        result.key_levels = [_scoring_number(value, 'key level') for value in pattern.key_levels]
        if any(value <= 0 for value in result.key_levels):raise ValueError('Key levels must be positive')
        if not math.isfinite(result.rr):raise ValueError('Signal R:R exceeds finite range')
        return result
    except (AttributeError, TypeError, OverflowError) as exc:
        raise ValueError('Malformed scoring candidate') from exc


# ─────────────────────────────────────────────────────────────────
#  CONFIDENCE RECALIBRATOR
# ─────────────────────────────────────────────────────────────────

def recalibrate_confidence(pattern, htf_bias: dict, regime: dict,
                           kz_active: bool, kz_name: str) -> Tuple[float, str, str]:
    """
    Adjusts a directional confidence score with a points-based system.
    This arithmetic score is not a calibrated win probability.
    Returns: (new_confidence: float, grade: str, blocking_reason: str)
    
    Existing scoring policy (unchanged):
      HTF aligned: +3 to +5; opposing strength >=4 blocks, otherwise -4.
      Killzone: +3 active; M1/M5 outside windows: -2.
      Aligned trending regime: +3; volatile: -3; ranging CHART/SMC: -2.
      R:R >=3: +2; >=2: +1; <1.5: -2.
      Original confidence +2 per point, clamped to 45–97; grades also use points.
    
    Blocking reasons cause confidence to drop to 0 (signal suppressed).
    """
    from patterns import Direction  # avoid circular; Direction is simple enum

    pattern = _scoring_snapshot(pattern)
    if not isinstance(kz_active, (bool, np.bool_)):
        raise ValueError('Killzone flag must be boolean')
    if not isinstance(kz_name, str):raise ValueError('Killzone name must be text')
    if not isinstance(htf_bias, dict) or not isinstance(regime, dict):
        raise ValueError('Scoring context must be dictionaries')
    htf = htf_bias.get('bias', 'NEUTRAL')
    strength = _scoring_number(htf_bias.get('strength', 0), 'HTF strength')
    if htf not in ('BULL', 'BEAR', 'NEUTRAL') or not 0 <= strength <= 10:
        raise ValueError('Invalid HTF bias or strength')
    if regime.get('name', 'NEUTRAL') not in ('NEUTRAL', 'TRENDING_UP', 'TRENDING_DOWN', 'VOLATILE', 'RANGING'):
        raise ValueError('Unknown scoring regime')
    direction = pattern.direction
    blocking_reason = ""
    points = 0
    grade_notes = []

    # ── 1. HTF Bias Gate (most important) ──────────────────────
    htf = htf_bias.get("bias", "NEUTRAL")
    htf_strength = strength

    if direction == Direction.BULLISH:
        if htf == "BEAR" and htf_strength >= 4:
            return 0.0, "X", f"BLOCKED: H1/H4 bearish bias (strength={htf_strength}) — BUY signal suppressed"
        elif htf == "BEAR":
            points -= 4; grade_notes.append("HTF against (-4)")
        elif htf == "BULL":
            pts = 3 + min(2, htf_strength // 3)
            points += pts; grade_notes.append(f"HTF aligned (+{pts})")
        # else NEUTRAL: no change

    elif direction == Direction.BEARISH:
        if htf == "BULL" and htf_strength >= 4:
            return 0.0, "X", f"BLOCKED: H1/H4 bullish bias (strength={htf_strength}) — SELL signal suppressed"
        elif htf == "BULL":
            points -= 4; grade_notes.append("HTF against (-4)")
        elif htf == "BEAR":
            pts = 3 + min(2, htf_strength // 3)
            points += pts; grade_notes.append(f"HTF aligned (+{pts})")

    # ── 2. Killzone bonus ────────────────────────────────────────
    tf = pattern.timeframe
    if kz_active:
        points += 3; grade_notes.append(f"In {kz_name} (+3)")
    elif tf in ("M1", "M5") and not kz_active:
        points -= 2; grade_notes.append("M1/M5 outside KZ (-2)")

    # ── 3. Regime match ──────────────────────────────────────────
    regime_name = regime.get("name", "NEUTRAL")
    if direction == Direction.BULLISH and regime_name == "TRENDING_UP":
        points += 3; grade_notes.append("Regime=TRENDING_UP (+3)")
    elif direction == Direction.BEARISH and regime_name == "TRENDING_DOWN":
        points += 3; grade_notes.append("Regime=TRENDING_DOWN (+3)")
    elif regime_name == "VOLATILE":
        points -= 3; grade_notes.append("Volatile regime (-3)")
    elif regime_name == "RANGING" and pattern.ptype.value in ("CHART", "SMC"):
        # Breakout patterns are unreliable in ranging markets
        points -= 2; grade_notes.append("Range market, trend pattern (-2)")

    # ── 4. RR quality ─────────────────────────────────────────────
    rr = pattern.rr
    if rr >= 3.0:
        points += 2; grade_notes.append(f"RR={rr:.1f} (+2)")
    elif rr >= 2.0:
        points += 1; grade_notes.append(f"RR={rr:.1f} (+1)")
    elif rr < 1.5:
        points -= 2; grade_notes.append(f"RR={rr:.1f} too low (-2)")

    # ── 5. Map to confidence ─────────────────────────────────────
    # Base from original pattern confidence (already 60–92%)
    base = pattern.confidence
    # Normalise points: each point worth ~2% confidence
    adjusted = base + (points * 2.0)
    adjusted = max(45.0, min(97.0, adjusted))

    # ── 6. Assign grade ──────────────────────────────────────────
    if adjusted >= 85 and points >= 5:
        grade = "A"
    elif adjusted >= 75 and points >= 2:
        grade = "B"
    elif adjusted >= 65:
        grade = "C"
    else:
        grade = "D"

    return round(adjusted, 1), grade, ""


# ─────────────────────────────────────────────────────────────────
#  DYNAMIC SL/TP ADJUSTER
# ─────────────────────────────────────────────────────────────────

def adjust_sl_tp(pattern, regime: dict):
    """
    Re-calculates SL and TP using regime-specific ATR multiples.
    Returns updated (entry, stop_loss, take_profit).
    """
    from patterns import Direction

    pattern = _scoring_snapshot(pattern)
    if not isinstance(regime, dict):raise ValueError('Adjustment regime must be a dictionary')
    if pattern.direction == Direction.NEUTRAL:
        return pattern.stop_loss, pattern.take_profit
    atr = _scoring_number(regime.get("atr", abs(pattern.entry - pattern.stop_loss)), 'ATR')
    sl_mult = _scoring_number(regime.get("sl_mult", 1.5), 'stop multiple')
    tp_mult = _scoring_number(regime.get("tp_mult", 3.0), 'target multiple')
    if min(atr, sl_mult, tp_mult) <= 0:raise ValueError('ATR and multiples must be positive')

    cur = pattern.entry
    if pattern.direction == Direction.BULLISH:
        sl = float(cur - sl_mult * atr)
        tp = float(cur + tp_mult * atr)
    elif pattern.direction == Direction.BEARISH:
        sl = float(cur + sl_mult * atr)
        tp = float(cur - tp_mult * atr)
    else:
        sl, tp = pattern.stop_loss, pattern.take_profit

    if not all(math.isfinite(value) and value > 0 for value in (sl, tp)):
        raise ValueError('Adjusted levels must be finite and positive')
    if not (sl < cur < tp if pattern.direction == Direction.BULLISH else tp < cur < sl):
        raise ValueError('Adjusted levels have invalid directional geometry')
    return sl, tp


# ─────────────────────────────────────────────────────────────────
#  SIGNAL DEDUPLICATOR  (one signal per direction per TF per 15min)
# ─────────────────────────────────────────────────────────────────

class SignalDedup:
    """Prevents signal floods from same bar firing 20 identical patterns."""

    def __init__(self, window_minutes: int = 15):
        normalized = integer(window_minutes, 'window_minutes', 1)
        try:self.window = timedelta(minutes=normalized)
        except OverflowError as exc:raise ValueError('window_minutes exceeds supported duration') from exc
        self._width_us = (self.window.days*86400+self.window.seconds)*1_000_000
        self._seen: Dict[str, datetime] = {}
        self._lock = threading.RLock()

    @staticmethod
    def _epoch_us(moment):
        elapsed=moment-datetime(1970,1,1,tzinfo=UTC)
        return (elapsed.days*86400+elapsed.seconds)*1_000_000+elapsed.microseconds

    def _bucket(self, now: Optional[datetime]) -> tuple[datetime, str]:
        moment=utc_stamp(datetime.now(UTC) if now is None else now,'dedup evaluation time')
        start_us=self._epoch_us(moment)//self._width_us*self._width_us
        try:bucket=datetime(1970,1,1,tzinfo=UTC)+timedelta(microseconds=start_us)
        except OverflowError as exc:raise ValueError('Dedup bucket outside supported calendar') from exc
        return moment,bucket.isoformat()

    def _key(self, pattern, bucket):
        return f"{pattern.direction.value}_{pattern.timeframe}_{bucket}"

    def _live_seen(self, moment):
        current=self._epoch_us(moment)
        # Expiry belongs to the epoch-anchored bucket, not last observation age.
        # Integer endpoints also work when a final bucket ends past year 9999.
        return {key:value for key,value in self._seen.items()
                if (self._epoch_us(utc_stamp(value,'dedup stored time'))//self._width_us+1)*self._width_us>current}

    def is_duplicate(self, pattern, now: Optional[datetime] = None) -> bool:
        moment,bucket=self._bucket(now)
        with self._lock:return self._key(pattern,bucket) in self._seen

    def register(self, pattern, now: Optional[datetime] = None):
        moment,bucket=self._bucket(now);key=self._key(pattern,bucket)
        with self._lock:
            live=self._live_seen(moment);live[key]=moment;self._seen=live

    def claim(self, pattern, now: Optional[datetime] = None) -> bool:
        """One in-process atomic check/register, not a broker/portfolio reservation."""
        moment,bucket=self._bucket(now);key=self._key(pattern,bucket)
        with self._lock:
            live=self._live_seen(moment)
            if key in live:return False
            live[key]=moment;self._seen=live;return True


# ─────────────────────────────────────────────────────────────────
#  PATTERN RANKER  (selects the single BEST signal per TF per side)
# ─────────────────────────────────────────────────────────────────

# Higher-quality pattern types preferred
PTYPE_PRIORITY = {
    "PROBABILITY":  10,
    "SMC":          9,
    "CHART":        8,
    "HTF_BIAS":     8,
    "INDICATOR":    7,
    "FIBONACCI":    7,
    "SR":           6,
    "KILLZONE":     6,
    "CANDLE":       5,
    "VOLUME":       5,
    "BILLWILLIAMS": 4,
    "SESSION":      3,
    "GOLD":         3,
}

# Patterns to de-prioritize (too noisy, low forward win rate)
DEPRIORITIZED = {
    "Doji", "Inside Bar (Compression)", "Bullish Exhaustion", "Bearish Exhaustion",
    "Price Above EMA200", "Price Below EMA200", "ADX Weak/Ranging",
    "BB Squeeze (Breakout Imminent)", "CCI Oversold", "CCI Overbought",
    "Parabolic SAR",
}

def rank_patterns(patterns: list) -> list:
    """All validated snapshots, ordered by grade, type, then adjusted confidence.

    Stable ties retain input order. The existing noisy-name penalty is a
    within-type confidence adjustment, not permission to reverse type priority.
    """
    if not isinstance(patterns, (list, tuple)):
        raise ValueError('Ranking candidates must be a sequence')
    grade_order = {"A": 4, "B": 3, "C": 2, "D": 1, "X": 0}
    snapshots = []
    for pattern in patterns:
        candidate = _scoring_snapshot(pattern)
        grade = getattr(candidate, '_grade', 'C')
        if type(grade) is not str or grade not in grade_order:
            raise ValueError('Unknown ranking grade')
        snapshots.append(candidate)

    def score(p):
        grade = getattr(p, '_grade', 'C')
        penalty = -5 if p.name in DEPRIORITIZED else 0
        return (grade_order[grade], PTYPE_PRIORITY[p.ptype.value], p.confidence + penalty)

    return sorted(snapshots, key=score, reverse=True)


# ─────────────────────────────────────────────────────────────────
#  MASTER SIGNAL FILTER
# ─────────────────────────────────────────────────────────────────

class SignalFilter:
    """
    Drop-in signal filter for XAUUSDScanner.

    Usage:
        sf = SignalFilter(min_confidence=72, min_grade="B")
        ...
        # Instead of filtering in scanner.py:
        filtered_results, bias, regime, kz_active, kz_name = sf.process(scan_results, htf_dfs)
        # Only filtered_results has the same grouping shape as scan_results.
    """

    def __init__(self, min_confidence: float = 72.0, min_grade: str = "B",
                 max_per_tf_per_side: int = 2, dedup_window_min: int = 15):
        confidence = finite_number(min_confidence, 'minimum confidence')
        if not 0 <= confidence <= 100:raise ValueError('minimum confidence must be in [0,100]')
        self._grade_order = {"A": 4, "B": 3, "C": 2, "D": 1, "X": 0}
        if type(min_grade) is not str or min_grade not in self._grade_order:
            raise ValueError('min_grade must be A/B/C/D/X')
        maximum = integer(max_per_tf_per_side, 'max_per_tf_per_side', 1)
        self.min_conf = confidence
        self.min_grade = min_grade
        self.max_each = maximum
        self.dedup = SignalDedup(dedup_window_min)

    def process(
        self,
        scan_results: dict,
        htf_dfs: dict,
        *,
        as_of: Optional[datetime] = None,
        apply_dedup: bool = True,
    ) -> dict:
        """
        scan_results: {tf: [Pattern, ...]}
        htf_dfs:      {"H1": df, "H4": df}  — can have None values
        Returns (filtered, htf_bias, regime, kz_active, kz_name).
        Scoring/routing failures occur before claims; claims remain per-key.
        """
        if not isinstance(apply_dedup, (bool, np.bool_)):
            raise ValueError('apply_dedup must be boolean')
        apply_dedup = bool(apply_dedup)
        # Capture one evaluation instant before HTF work or dedup side effects.
        moment = utc_stamp(datetime.now(UTC) if as_of is None else as_of, 'filter evaluation time')
        from data_manager import TIMEFRAME_MINUTES
        from patterns import Direction, valid_pattern_geometry
        if not isinstance(scan_results, dict) or not isinstance(htf_dfs, dict):
            raise ValueError('Scan results and HTF frames must be dictionaries')
        snapshot = {}
        for tf, candidates in scan_results.items():
            if type(tf) is not str or tf not in TIMEFRAME_MINUTES:
                raise ValueError('Unsupported scan timeframe')
            if not isinstance(candidates, (list, tuple)):
                raise ValueError('Scan candidates must be a sequence')
            snapshot[tf] = []
            for candidate in candidates:
                if getattr(candidate, 'timeframe', None) != tf:
                    raise ValueError('Signal/group timeframe mismatch')
                # Normalize owned consumed arithmetic before the strict raw
                # detector guard. Public scoring adapters support numeric text
                # and Decimal; callers must not be mutated or rejected merely
                # because the raw detector-output contract is stricter.
                geometry=copy.copy(candidate)
                try:
                    for key in ('confidence','entry','stop_loss','take_profit'):
                        setattr(geometry,key,_scoring_number(getattr(candidate,key),key))
                except (AttributeError,ValueError,TypeError,OverflowError):
                    continue
                if not valid_pattern_geometry(geometry) or geometry.direction == Direction.NEUTRAL:
                    continue
                snapshot[tf].append(_scoring_snapshot(geometry, tf))
        # 1. Build HTF bias from H1 + H4 data
        raw_h1,raw_h4 = htf_dfs.get("H1"),htf_dfs.get("H4")
        df_h1 = None if raw_h1 is None else _indicator_frame(raw_h1)
        df_h4 = None if raw_h4 is None else _indicator_frame(raw_h4)
        htf_bias = compute_htf_bias(df_h1, df_h4)

        # 2. Determine regime from H1 (most reliable)
        regime = compute_regime(df_h1) if df_h1 is not None and len(df_h1) > 50 else {
            "name": "NEUTRAL", "atr": 15, "sl_mult": 1.5, "tp_mult": 3.0
        }

        # 3. Check killzone
        kz_active, kz_name = in_killzone(moment)

        filtered = {}
        for tf, patterns in snapshot.items():
            if not patterns:
                filtered[tf] = []
                continue

            upgraded = []
            for p in patterns:
                # Skip neutral signals unless they're informational
                from patterns import Direction, valid_pattern_geometry
                if not valid_pattern_geometry(p) or p.direction == Direction.NEUTRAL:
                    continue

                # Skip already-deprioritized noisy patterns outright
                if p.name in DEPRIORITIZED:
                    continue

                # Recalibrate confidence
                new_conf, grade, block_reason = recalibrate_confidence(
                    p, htf_bias, regime, kz_active, kz_name
                )

                if block_reason:
                    continue  # HTF gate blocked this signal

                # Clone pattern with upgraded values (module-level copy import).
                up = copy.copy(p)
                up.confidence = new_conf
                # Preserve detector/structure invalidation and target levels.
                # The regime ATR is calculated from H1 and must not overwrite
                # M1/M5/M15 levels as though it were their native ATR.
                up.stop_loss  = p.stop_loss
                up.take_profit = p.take_profit
                up._grade     = grade
                up.notes      = f"[Grade {grade} | HTF={htf_bias['bias']} str={htf_bias['strength']} | Regime={regime['name']} | {'KZ:'+kz_name if kz_active else 'No KZ'}] " + up.notes

                upgraded.append(up)

            # 4. Filter by min confidence and grade
            min_grade_val = self._grade_order.get(self.min_grade, 2)
            qualified = [
                p for p in upgraded
                if p.confidence >= self.min_conf
                and self._grade_order.get(getattr(p, "_grade", "C"), 0) >= min_grade_val
            ]

            # 5. Rank and limit per side
            ranked = rank_patterns(qualified)

            from patterns import Direction
            bulls = [p for p in ranked if p.direction == Direction.BULLISH][:self.max_each]
            bears = [p for p in ranked if p.direction == Direction.BEARISH][:self.max_each]
            best  = bulls + bears

            filtered[tf] = best

        # Stage all scoring/ranking before any dedup claim. This prevents a
        # later group failure consuming earlier slots, but claims are still
        # per-key/per-instance, not a cross-process or whole-batch transaction.
        if apply_dedup:
            filtered = {tf: [p for p in candidates if self.dedup.claim(p, moment)]
                        for tf, candidates in filtered.items()}
        return filtered, htf_bias, regime, kz_active, kz_name


# ─────────────────────────────────────────────────────────────────
#  MULTI-TIMEFRAME CONFLUENCE SCORER  (upgraded version)
# ─────────────────────────────────────────────────────────────────

def compute_mtf_confluence(scan_results: dict, htf_bias: dict) -> dict:
    """Descriptive weighted directional shares, not probabilities or admission.

    Valid weights and bias thresholds are preserved. W1 retains the old
    fallback weight of 2 explicitly; unsupported timeframes no longer inherit it.
    Correlated/repeated signals are not independent evidence or deduplicated here.
    """
    from patterns import Direction
    if not isinstance(scan_results, dict) or not isinstance(htf_bias, dict):
        raise ValueError('Confluence inputs must be dictionaries')
    htf = htf_bias.get('bias', 'NEUTRAL')
    strength = _scoring_number(htf_bias.get('strength', 0), 'HTF strength')
    if type(htf) is not str or htf not in ('BULL', 'BEAR', 'NEUTRAL') or not 0 <= strength <= 10:
        raise ValueError('Invalid confluence HTF bias or strength')
    context = copy.deepcopy(htf_bias)
    context.update(bias=htf, strength=strength)
    weights = {'M1': 1, 'M5': 2, 'M15': 3, 'M30': 3, 'H1': 5, 'H4': 7, 'D1': 10, 'W1': 2}
    buy_values, sell_values = [], []
    buy_count = sell_count = 0
    votes = {}
    for tf, candidates in scan_results.items():
        if type(tf) is not str or tf not in weights:
            raise ValueError('Unsupported confluence timeframe')
        if not isinstance(candidates, (list, tuple)):
            raise ValueError('Confluence candidates must be a sequence')
        bulls, bears = [], []
        for pattern in candidates:
            if getattr(pattern, 'timeframe', None) != tf:
                raise ValueError('Signal/confluence timeframe mismatch')
            direction = getattr(pattern, 'direction', None)
            if not isinstance(direction, Direction):raise ValueError('Unknown confluence direction')
            if direction == Direction.NEUTRAL:
                continue  # Informational WATCH levels need not be executable.
            candidate = _scoring_snapshot(pattern, tf)
            if direction == Direction.BULLISH:
                bulls.append(candidate.confidence * weights[tf]);buy_count += 1
            else:
                bears.append(candidate.confidence * weights[tf]);sell_count += 1
        tb, ts = finite_sum(bulls), finite_sum(bears)
        buy_values.append(tb);sell_values.append(ts)
        votes[tf] = 'BUY' if tb > ts else 'SELL' if ts > tb else 'NEUTRAL'

    signal_buy, signal_sell = finite_sum(buy_values), finite_sum(sell_values)
    signal_weight = finite_sum((signal_buy, signal_sell))
    htf_weight = strength * 50 if htf != 'NEUTRAL' else 0.0
    bull_score = finite_sum((signal_buy, htf_weight if htf == 'BULL' else 0.0))
    bear_score = finite_sum((signal_sell, htf_weight if htf == 'BEAR' else 0.0))
    total = finite_sum((bull_score, bear_score))
    source = ('SIGNALS_AND_HTF' if signal_weight > 0 and htf_weight > 0 else
              'SIGNALS_ONLY' if signal_weight > 0 else
              'HTF_ONLY' if htf_weight > 0 else 'NONE')
    result = {'buy': buy_count, 'sell': sell_count, 'tf_votes': votes,
              'htf_bias': context, 'score_kind': 'DIRECTIONAL_EVIDENCE_SHARE',
              'evidence_source': source}
    if total == 0:
        return {**result, 'bias': 'NEUTRAL', 'score': None,
                'buy_share_pct': None, 'sell_share_pct': None,
                'guidance': 'No weighted directional evidence; score unavailable.'}
    bp = bull_score / total * 100
    sp = 100.0 - bp
    if bp > 68:
        bias, description = 'BULLISH', f'Strong BUY directional evidence share ({bp:.0f}%).'
    elif sp > 68:
        bias, description = 'BEARISH', f'Strong SELL directional evidence share ({sp:.0f}%).'
    elif bp > 56:
        bias, description = 'BULLISH', f'Moderate BUY directional evidence share ({bp:.0f}%).'
    elif sp > 56:
        bias, description = 'BEARISH', f'Moderate SELL directional evidence share ({sp:.0f}%).'
    else:
        bias, description = 'MIXED', f'Conflicting directional evidence: BUY={bp:.0f}% vs SELL={sp:.0f}%.'
    if source == 'HTF_ONLY':
        description = f"HTF-only {'BUY' if htf == 'BULL' else 'SELL'} bias; no weighted signal confirmation."
    guidance = description + ' Review risk and confirmation; not a win probability or trade instruction.'
    return {**result, 'bias': bias, 'score': int(max(bp, sp)),
            'buy_share_pct': bp, 'sell_share_pct': sp, 'guidance': guidance}


# ─────────────────────────────────────────────────────────────────
#  TRADE QUALITY REPORT  (printed to console / shown in dashboard)
# ─────────────────────────────────────────────────────────────────

def format_signal_report(pattern, htf_bias: dict, regime: dict,
                          kz_active: bool, kz_name: str) -> str:
    grade = getattr(pattern, "_grade", "?")
    stars = {"A": "★★★", "B": "★★☆", "C": "★☆☆", "D": "☆☆☆"}.get(grade, "?")
    kz_str = f"✅ {kz_name}" if kz_active else "⚠️ Outside KZ"

    lines = [
        f"╔═══════════════════════════════════════════",
        f"║ {stars} Grade {grade}  |  {pattern.timeframe}  |  {pattern.signal}",
        f"║ {pattern.name}",
        f"╠═══════════════════════════════════════════",
        f"║ Confidence : {pattern.confidence:.0f}%",
        f"║ Entry      : {pattern.entry:.2f}",
        f"║ Stop Loss  : {pattern.stop_loss:.2f}  (Risk: {abs(pattern.entry-pattern.stop_loss):.2f})",
        f"║ Take Profit: {pattern.take_profit:.2f}  (R:R {pattern.rr})",
        f"╠═══════════════════════════════════════════",
        f"║ HTF Bias   : {htf_bias['bias']} (strength {htf_bias['strength']}/10)",
        f"║ Regime     : {regime['name']}  (ATR={regime['atr']:.1f})",
        f"║ Session    : {kz_str}",
        f"╠═══════════════════════════════════════════",
        f"║ {pattern.notes[:120]}",
        f"╚═══════════════════════════════════════════",
    ]
    return "\n".join(lines)
