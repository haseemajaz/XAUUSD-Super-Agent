"""Closed-candle session labels for dashboard context, not directional signals.

This intentionally bypasses the signal confidence threshold, because the
session detector emits neutral context with low confidence for some hours.
It must never be fed into directional scoring or alerts. Validated labels may be saved as context metadata.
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


def validated_session_metadata(rows, timeframe, as_of):
    """Validate same-timeframe neutral context; never substitute a signal."""
    from datetime import datetime, timezone, timedelta
    import re
    unavailable={'status':'unavailable','name':'','decision_time_utc':''}
    if timeframe not in SUPPORTED or not isinstance(rows,list) or not isinstance(as_of,datetime) or as_of.tzinfo is None or as_of.utcoffset() is None:
        return unavailable
    candidates=[x for x in rows if isinstance(x,dict) and x.get('timeframe')==timeframe and x.get('type')=='SESSION']
    if not candidates:return unavailable
    normalized=[]
    try:
        for x in candidates:
            text=x.get('decision_time_utc');name=x.get('name')
            if x.get('direction')!='NEUTRAL' or name not in LABELS or not isinstance(text,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)',text):return unavailable
            when=datetime.fromisoformat(text.replace('Z','+00:00'))
            if when.utcoffset()!=timedelta(0) or when>as_of.astimezone(timezone.utc)+timedelta(seconds=1):return unavailable
            h=when.hour
            expected=('London Open Session' if 7<=h<9 else 'London Session (Outside Opening Window)' if 9<=h<12 else 'London/NY Overlap (Peak Liquidity)' if 12<=h<17 else 'NY Session' if 17<=h<21 else 'Asian Session (Consolidation)' if h>=22 or h<7 else 'Dead Zone (Avoid Trading)')
            if name!=expected:return unavailable
            normalized.append((name,when))
        if len(set(normalized))!=1:return unavailable
        name,when=normalized[0]
        return {'status':'available','name':name,'decision_time_utc':when.isoformat()}
    except (ValueError,TypeError,OverflowError):return unavailable
