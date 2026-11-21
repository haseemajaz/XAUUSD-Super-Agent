"""H1 bias context from closed H1 candles, separate from trade-signal filters."""
from patterns import detect_htf_bias, Direction, PatternType, valid_pattern_geometry
from session_clock import decision_time

def unavailable(reason="H1 context unavailable"):
    return {"status":"UNAVAILABLE", "direction":None, "decision_time_utc":None, "reason":reason}

def collect_h1_context(frame):
    try:
        when = decision_time(frame, "H1")
        rows = detect_htf_bias(frame, "H1")
        if not isinstance(rows, (list, tuple)) or len(rows) != 1:
            return unavailable("H1 bias detector did not produce one valid result")
        row = rows[0]
        if (row.timeframe != "H1" or row.ptype is not PatternType.HTF_BIAS
                or row.direction not in (Direction.BULLISH, Direction.BEARISH, Direction.NEUTRAL)
                or not valid_pattern_geometry(row) or when is None):
            return unavailable("H1 bias detector result is invalid")
        return {"status":"AVAILABLE", "direction":row.direction.value,
                "decision_time_utc":when.isoformat(), "reason":"H1 closed-candle bias detector"}
    except Exception:
        return unavailable("H1 bias calculation failed")
