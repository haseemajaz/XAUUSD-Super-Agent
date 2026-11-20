"""Strongest-positive-per-category voting, not statistical independence.

The score is a normalized directional margin, not a calibrated win probability.
Lightweight signal/ptype.value/confidence objects remain supported; upstream
qualification is still required for temporal provenance and executable admission.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import math
import numpy as np
from research_statistics import finite_number, finite_sum, integer


GROUPS = {
    "SMC": "STRUCTURE", "SR": "STRUCTURE", "CHART": "STRUCTURE",
    "INDICATOR": "MOMENTUM", "BILLWILLIAMS": "MOMENTUM",
    "CANDLE": "CANDLE", "VOLUME": "VOLUME",
    "HTF_BIAS": "MACRO", "PROBABILITY": "MACRO",
    "FIBONACCI": "LEVELS", "KILLZONE": "SESSION",
    "SESSION": "SESSION", "GOLD": "SESSION",
}

WEIGHTS = {
    "STRUCTURE": 1.4, "MACRO": 1.4, "MOMENTUM": 1.0,
    "VOLUME": 1.0, "CANDLE": 0.8, "LEVELS": 0.8, "SESSION": 0.5,
}


@dataclass(frozen=True)
class VoteResult:
    side: str
    score: float
    buy_score: float
    sell_score: float
    agreeing_groups: int
    conflict: bool
    groups: dict
    reason: str


def validate_min_groups(value):
    """A genuine positive quorum; impossible large quorums safely yield WAIT."""
    return integer(value, 'min_groups', 1)


def _numeric(value, label):
    if isinstance(value, (datetime, timedelta, np.datetime64, np.timedelta64,
                          np.ndarray, complex, np.complexfloating, list, tuple, dict)):
        raise ValueError(label + ' must be a real numeric scalar')
    return finite_number(value, label)


def _candidate(pattern, timeframe):
    """Validate consumed fields; optional rich fields cannot contradict them."""
    try:
        side = pattern.signal
        if type(side) is not str or side not in ('BUY', 'SELL', 'WATCH'):
            raise ValueError('Unknown voter signal side')
        if getattr(pattern, 'timeframe', timeframe) != timeframe:
            raise ValueError('Signal/voter timeframe mismatch')
        if hasattr(pattern, 'direction'):
            from patterns import Direction
            declared = pattern.direction
            if not isinstance(declared, Direction):raise ValueError('Unknown declared voter direction')
            expected = {Direction.BULLISH:'BUY', Direction.BEARISH:'SELL', Direction.NEUTRAL:'WATCH'}[declared]
            if side != expected:raise ValueError('Declared direction contradicts voter signal')
        if side == 'WATCH':return None
        kind = pattern.ptype.value
        if type(kind) is not str or kind not in GROUPS:
            raise ValueError('Unknown voter pattern category')
        confidence = _numeric(pattern.confidence, 'voter confidence')
        if not 0 <= confidence <= 100:raise ValueError('Voter confidence must be in [0,100]')
        fields = ('entry', 'stop_loss', 'take_profit')
        present = [hasattr(pattern, key) for key in fields]
        if any(present):
            if not all(present):raise ValueError('Voter geometry must include all price fields')
            entry, stop, target = [_numeric(getattr(pattern, key), key) for key in fields]
            if min(entry, stop, target) <= 0 or not (stop < entry < target if side == 'BUY' else target < entry < stop):
                raise ValueError('Invalid voter directional geometry')
            if not math.isfinite(abs(target-entry)/abs(entry-stop)):
                raise ValueError('Voter R:R exceeds finite range')
        if confidence == 0:return None
        group = GROUPS[kind]
        strength = confidence / 100 * WEIGHTS[group]
        if not math.isfinite(strength) or strength <= 0:
            raise ValueError('Positive voter confidence has no representable positive strength')
        return side, group, strength
    except (AttributeError, TypeError, OverflowError) as exc:
        raise ValueError('Malformed voter candidate') from exc


def vote(results: dict, min_groups=2) -> VoteResult:
    minimum = validate_min_groups(min_groups)
    from data_manager import TIMEFRAME_MINUTES
    if not isinstance(results, dict):raise ValueError('Voter results must be a dictionary')
    evidence = {"BUY": {}, "SELL": {}}
    for timeframe, patterns in results.items():
        if type(timeframe) is not str or timeframe not in TIMEFRAME_MINUTES:
            raise ValueError('Unsupported voter timeframe')
        if not isinstance(patterns, (list, tuple)):
            raise ValueError('Voter candidates must be a sequence')
        for pattern in patterns:
            parsed = _candidate(pattern, timeframe)
            if parsed is None:continue
            side, group, strength = parsed
            evidence[side][group] = max(evidence[side].get(group, 0.0), strength)
    buy = finite_sum(evidence['BUY'].values())
    sell = finite_sum(evidence['SELL'].values())
    total = finite_sum((buy, sell))
    if total == 0:
        return VoteResult('WAIT', 0.0, buy, sell, 0, False, evidence, 'No positive directional evidence')
    if buy == sell:
        return VoteResult('WAIT', 0.0, buy, sell, 0, True, evidence,
                          'Balanced positive opposing evidence; no preferred side')
    side = 'BUY' if buy > sell else 'SELL'
    winning, losing = (buy, sell) if side == 'BUY' else (sell, buy)
    groups = len(evidence[side])
    conflict = losing >= winning * 0.65
    # Positive checked totals need no arbitrary denominator floor. This keeps
    # the normalized margin scale-invariant for small representable evidence.
    margin = (winning - losing) / total
    if groups < minimum:
        return VoteResult('WAIT', margin, buy, sell, groups, conflict, evidence,
                          f'Only {groups} positive distinct evidence group(s)')
    if conflict:
        return VoteResult('WAIT', margin, buy, sell, groups, True, evidence,
                          'Opposing evidence is too strong')
    return VoteResult(side, margin, buy, sell, groups, False, evidence,
                      f'{groups} positive distinct groups support {side}; score is a directional margin, not a win probability')
