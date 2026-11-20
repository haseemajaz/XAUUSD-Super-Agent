"""Runtime feed, candle, error, and cycle-latency health state."""

from __future__ import annotations

from datetime import datetime, timezone
from research_statistics import finite_number


class HealthMonitor:
    def __init__(self, max_tick_age_seconds=30, max_cycle_seconds=30):
        self.max_tick_age = finite_number(max_tick_age_seconds, "Maximum tick age")
        self.max_cycle = finite_number(max_cycle_seconds, "Maximum cycle duration")
        if (
            self.max_tick_age <= 0
            or self.max_cycle <= 0
        ):
            raise ValueError("Health thresholds must be finite and positive")
        self.last_tick_utc = None
        self.last_cycle_seconds = None
        self.last_candles = {}
        self.consecutive_errors = 0

    def tick(self, observed_at=None):
        stamp = datetime.now(timezone.utc) if observed_at is None else observed_at
        if not isinstance(stamp, datetime) or stamp.utcoffset() is None:
            raise ValueError("tick timestamp must be timezone-aware")
        self.last_tick_utc = stamp.astimezone(timezone.utc)

    def candle(self, timeframe, open_time):
        from signal_lifecycle import TIMEFRAME_SECONDS
        if timeframe not in TIMEFRAME_SECONDS:
            raise ValueError("Unsupported candle timeframe")
        if not isinstance(open_time, datetime) or open_time.utcoffset() is None:
            raise ValueError("Candle timestamp must be timezone-aware")
        self.last_candles[timeframe] = open_time.astimezone(timezone.utc).isoformat()

    def cycle(self, seconds):
        value = finite_number(seconds, "Cycle duration")
        if value < 0:
            raise ValueError("cycle seconds must be finite and nonnegative")
        self.last_cycle_seconds = value
        self.consecutive_errors = 0

    def error(self):
        self.consecutive_errors += 1

    def snapshot(self, as_of=None):
        from live_readiness import candle_readiness
        now = datetime.now(timezone.utc) if as_of is None else as_of
        if not isinstance(now, datetime) or now.utcoffset() is None:
            raise ValueError("Health evaluation timestamp must be timezone-aware")
        tick_age = (
            (now - self.last_tick_utc).total_seconds()
            if self.last_tick_utc else None
        )
        issues = []
        candle_status = {}
        for tf, stamp in self.last_candles.items():
            try:
                candle_status[tf] = candle_readiness(tf, datetime.fromisoformat(stamp), as_of=now)
            except ValueError as exc:
                issues.append(str(exc))
                candle_status[tf] = {"status": "UNAVAILABLE", "reason": str(exc)}
        if tick_age is None or tick_age > self.max_tick_age:
            issues.append("tick feed stale")
        elif tick_age < -1:
            issues.append("tick timestamp is in the future")
        if (
            self.last_cycle_seconds is not None
            and self.last_cycle_seconds > self.max_cycle
        ):
            issues.append("scanner cycle slow")
        if self.consecutive_errors >= 3:
            issues.append("repeated scanner errors")
        return {
            "healthy": not issues,
            "issues": issues,
            "tick_age_seconds": tick_age,
            "last_cycle_seconds": self.last_cycle_seconds,
            "consecutive_errors": self.consecutive_errors,
            "last_candles": dict(self.last_candles),
            "candle_readiness": candle_status,
        }
