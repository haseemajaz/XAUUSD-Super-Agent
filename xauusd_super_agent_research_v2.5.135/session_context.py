"""Closed-candle session labels for dashboard context, not directional signals.

This intentionally bypasses the signal confidence threshold, because the
session detector emits neutral context with low confidence for some hours.
It must never be fed into directional scoring, alerts, or stored setups.
"""
from patterns import Direction, PatternType, detect_session_and_gold, valid_pattern_geometry
from session_clock import decision_time

LABELS = frozenset({
    'London Open Session', 'London Session (Outside Opening Window)',
    'London/NY Overlap (Peak Liquidity)', 'NY Session',
    'Asian Session (Consolidation)', 'Dead Zone (Avoid Trading)',
})
SUPPORTED = frozenset({'M1', 'M5', 'M15', 'H1'})


def collect_session_context(frame, timeframe):
    if timeframe not in SUPPORTED:
        return []
    when = decision_time(frame, timeframe)
    if when is None:
        return []
    rows = []
    for pattern in detect_session_and_gold(frame, timeframe):
        if (pattern.ptype is PatternType.SESSION and pattern.direction is Direction.NEUTRAL
                and pattern.timeframe == timeframe and pattern.name in LABELS
                and valid_pattern_geometry(pattern)):
            rows.append({'type': 'SESSION', 'direction': 'NEUTRAL', 'timeframe': timeframe,
                         'name': pattern.name, 'decision_time_utc': when.isoformat()})
    return rows
