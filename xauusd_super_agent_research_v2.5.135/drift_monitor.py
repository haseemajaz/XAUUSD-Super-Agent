"""Quarantine strategies whose completed paper results materially degrade."""

from __future__ import annotations

from dataclasses import dataclass
import math
from datetime import datetime, timezone
from ledger_identity import stored_stamp, utc_stamp
from research_statistics import finite_mean, stored_resolved_r, finite_number, integer



@dataclass(frozen=True)
class DriftDecision:
    quarantined: bool
    sample_size: int
    expectancy_r: float | None
    win_rate: float | None
    reason: str
    total_sample_size: int = 0
    baseline_sample_size: int = 0
    baseline_expectancy_r: float | None = None
    baseline_win_rate: float | None = None
    expectancy_change_r: float | None = None
    win_rate_change_pp: float | None = None


class DriftMonitor:
    def __init__(self, ledger, min_trades=20, min_expectancy_r=-0.10,
                 min_win_rate=25.0, recent_trades=None,
                 baseline_trades=100):
        self.ledger = ledger
        self.min_trades = integer(min_trades, "min_trades", 1)
        self.recent_trades = integer(
            self.min_trades if recent_trades is None else recent_trades,
            "recent_trades", 1)
        self.baseline_trades = integer(baseline_trades, "baseline_trades", 1)
        if self.recent_trades < self.min_trades:
            raise ValueError("recent_trades cannot be smaller than min_trades")
        self.min_expectancy = finite_number(min_expectancy_r, "min_expectancy_r")
        self.min_win_rate = finite_number(min_win_rate, "min_win_rate")
        if not 0 <= self.min_win_rate <= 100:
            raise ValueError("Invalid drift thresholds")

    def evaluate(self, pattern_name, *, as_of=None) -> DriftDecision:
        now = utc_stamp(as_of if as_of is not None else datetime.now(timezone.utc), "as_of")
        with self.ledger._usable_scope():
            rows = self.ledger.db.execute("""
              SELECT id, status, pnl_r, opened_utc, closed_utc
              FROM trades WHERE pattern=? AND status IN ('WIN','LOSS')
            """, (pattern_name,)).fetchall()
        total = len(rows)
        valid = []
        try:
            for row in rows:
                value = stored_resolved_r(row["status"], row["pnl_r"])
                opened = stored_stamp(row["opened_utc"], "opened_utc")
                closed = stored_stamp(row["closed_utc"], "closed_utc")
                if (not math.isfinite(value) or not opened <= closed <= now
                        or row["status"] == "WIN" and value <= 0
                        or row["status"] == "LOSS" and value >= 0):
                    raise ValueError("Contradictory or invalid completed outcome")
                valid.append((closed, row["id"], value))
        except (ValueError, TypeError, OverflowError) as exc:
            return DriftDecision(True, 0, None, None,
                                 f"Quarantined: invalid completed evidence ({exc})",
                                 total_sample_size=total)
        valid.sort(key=lambda item: (item[0], item[1]), reverse=True)
        values = [item[2] for item in valid[:self.recent_trades + self.baseline_trades]]
        recent_values = values[:self.recent_trades]
        n = len(recent_values)
        if n < self.min_trades:
            return DriftDecision(False, n, None, None,
                                 f"Need {self.min_trades-n} more recent outcomes",
                                 total_sample_size=total)
        baseline_values = values[self.recent_trades:]
        baseline_n = len(baseline_values)
        try:
            expectancy = finite_mean(recent_values)
            baseline_expectancy = finite_mean(baseline_values) if baseline_n else None
        except ValueError as exc:
            return DriftDecision(True, n, None, None,
                                 f"Quarantined: unrepresentable completed statistics ({exc})",
                                 total_sample_size=total,
                                 baseline_sample_size=baseline_n)
        win_rate = 100.0 * sum(value > 0 for value in recent_values) / n
        baseline_win_rate = (
            100.0 * sum(value > 0 for value in baseline_values) / baseline_n
            if baseline_n else None
        )
        expectancy_change = (
            expectancy - baseline_expectancy
            if baseline_expectancy is not None else None
        )
        win_rate_change = (
            win_rate - baseline_win_rate
            if baseline_win_rate is not None else None
        )
        if expectancy_change is not None and not math.isfinite(expectancy_change):
            return DriftDecision(True, n, None, None,
                                 "Quarantined: non-finite outcome comparison",
                                 total_sample_size=total)
        quarantined = (
            expectancy < self.min_expectancy or win_rate < self.min_win_rate
        )
        status = (
            f"Quarantined: expectancy={expectancy:.3f}R, WR={win_rate:.1f}%"
            if quarantined else
            f"Healthy: expectancy={expectancy:.3f}R, WR={win_rate:.1f}%"
        )
        comparison = (
            f"; baseline={baseline_expectancy:.3f}R/"
            f"{baseline_win_rate:.1f}%"
            if baseline_n else "; baseline unavailable"
        )
        return DriftDecision(
            quarantined, n, expectancy, win_rate, status + comparison,
            total_sample_size=total,
            baseline_sample_size=baseline_n,
            baseline_expectancy_r=baseline_expectancy,
            baseline_win_rate=baseline_win_rate,
            expectancy_change_r=expectancy_change,
            win_rate_change_pp=win_rate_change,
        )