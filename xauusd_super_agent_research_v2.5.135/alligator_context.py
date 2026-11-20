"""Publish detector observations separately from trade-like signals.

The directional scanner filters out neutral and low-confidence patterns.
This context is descriptive only; do not feed it into scores, alerts, or orders.
"""
from patterns import Direction, PatternType, detect_bill_williams, valid_pattern_geometry
from session_clock import decision_time

LABEL_DIRECTIONS = {
    'Alligator SLEEPING — DO NOT TRADE': (Direction.NEUTRAL,),
    'Alligator EATING UP (Strong Uptrend)': (Direction.BULLISH,),
    'Alligator EATING DOWN (Strong Downtrend)': (Direction.BEARISH,),
    'Alligator AWAKENING': (Direction.BULLISH, Direction.BEARISH),
}
SUPPORTED = frozenset({'M1', 'M5', 'M15', 'H1'})


def collect_alligator_context(frame, timeframe):
    if timeframe not in SUPPORTED:
        return []
    when = decision_time(frame, timeframe)
    if when is None:
        return []
    result = []
    for p in detect_bill_williams(frame, timeframe):
        if (p.ptype is PatternType.BILLWILLIAMS and p.timeframe == timeframe
                and p.name in LABEL_DIRECTIONS and p.direction in LABEL_DIRECTIONS[p.name]
                and valid_pattern_geometry(p)):
            result.append({'type': 'BILLWILLIAMS', 'name': p.name,
                           'direction': p.direction.value, 'timeframe': timeframe,
                           'decision_time_utc': when.isoformat()})
    return result
