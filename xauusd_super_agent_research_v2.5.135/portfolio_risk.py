"""Persistent account-level paper risk limits layered above trade sizing."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
import math
import numpy as np
from fractions import Fraction
from research_statistics import stored_number, finite_number
from ledger_identity import legacy_stored_stamp, utc_stamp


@dataclass(frozen=True)
class PortfolioRiskConfig:
    max_open_risk_pct: float = 1.0
    max_weekly_loss_pct: float = 4.0
    max_consecutive_losses: int = 3
    loss_cooldown_hours: float = 2.0
    max_trades_per_session: int = 2
    max_open_trades: int = 2


@dataclass(frozen=True)
class PortfolioDecision:
    allowed: bool
    reason: str
    open_risk_pct: float | None
    weekly_pnl_pct: float | None
    consecutive_losses: int
    session_trades: int


def session_name(when):
    when = utc_stamp(when, "session timestamp")
    hour = when.hour
    if 0 <= hour < 7:
        return "ASIA"
    if 7 <= hour < 12:
        return "LONDON"
    if 12 <= hour < 21:
        return "NEW_YORK"
    return "OFF_HOURS"


class PortfolioRiskGuard:
    def __init__(self, ledger, config=None):
        self.ledger = ledger
        self.config = config or PortfolioRiskConfig()
        self._validate_config()

    def _validate_config(self):
        cfg = self.config
        finite_positive = {
            "max_open_risk_pct": cfg.max_open_risk_pct,
            "max_weekly_loss_pct": cfg.max_weekly_loss_pct,
        }
        numbers = {name: finite_number(value, name) for name, value in finite_positive.items()}
        for name, value in numbers.items():
            if value <= 0:
                raise ValueError(f"{name} must be finite and positive")
        cooldown = finite_number(cfg.loss_cooldown_hours, "loss_cooldown_hours")
        if cooldown < 0:
            raise ValueError("loss_cooldown_hours must be finite and nonnegative")
        for name, value in {
            "max_consecutive_losses": cfg.max_consecutive_losses,
            "max_trades_per_session": cfg.max_trades_per_session,
            "max_open_trades": cfg.max_open_trades,
        }.items():
            if (
                not isinstance(value, int) or isinstance(value, (bool, np.bool_))
                or value <= 0
            ):
                raise ValueError(f"{name} must be a positive integer")
        self.config = replace(
            cfg,
            max_open_risk_pct=numbers["max_open_risk_pct"],
            max_weekly_loss_pct=numbers["max_weekly_loss_pct"],
            loss_cooldown_hours=cooldown,
        )

    def evaluate(self, plan, now=None):
        # Keep this multi-query snapshot isolated from other threads sharing
        # the ledger connection. Admission and open remain a separate operation.
        moment = utc_stamp(datetime.now(timezone.utc) if now is None else now, "portfolio evaluation time")
        with self.ledger._usable_scope():
            return self._evaluate(plan, moment)

    def _evaluate(self, plan, now=None):
        now = utc_stamp(datetime.now(timezone.utc) if now is None else now, "portfolio evaluation time")
        cfg = self.config
        db = self.ledger.db
        ledger_error = None
        # Materialize once: validation, exposure, weekly marks, streaks and
        # session counts must describe the same SQLite statement snapshot.
        rows = db.execute("""
          SELECT id,status,opened_utc,closed_utc,risk_pct,pnl_r FROM trades
        """).fetchall()
        parsed = []
        for row in rows:
            if row['status'] not in {'OPEN', 'WIN', 'LOSS', 'EXPIRED', 'ERROR'}:
                ledger_error = 'Ledger contains an unknown trade status'
                break
            if row['status'] == 'OPEN' and (row['closed_utc'] is not None or row['pnl_r'] is not None):
                ledger_error = 'Ledger OPEN trade contains final closure evidence'
                break
            if row['status'] == 'OPEN' or row['pnl_r'] is not None:
                try:
                    risk = stored_number(row['risk_pct'], 'stored risk_pct')
                except ValueError:
                    risk = math.nan
                if row['risk_pct'] is None or risk <= 0:
                    ledger_error = 'Ledger contains trades with missing risk percentage or zero risk'
                    break
                if not math.isfinite(risk) or risk > 100:
                    ledger_error = 'Ledger contains non-native, non-finite or invalid risk percentage'
                    break
            if row['pnl_r'] is not None:
                try:
                    pnl = stored_number(row['pnl_r'], 'stored pnl_r')
                except ValueError:
                    pnl = math.nan
                if not math.isfinite(pnl):
                    ledger_error = 'Ledger contains non-native or non-finite P&L'
                    break
                if ((row['status'] == 'WIN' and pnl <= 0)
                        or (row['status'] == 'LOSS' and pnl >= 0)
                        or (row['status'] == 'ERROR' and pnl != 0)):
                    ledger_error = 'Ledger close status contradicts its P&L'
                    break
            if row['status'] in {'WIN', 'LOSS', 'EXPIRED'} and row['pnl_r'] is None:
                ledger_error = 'Ledger contains a closed trade with missing P&L'
                break
            try:
                opened = legacy_stored_stamp(row['opened_utc'], 'opened_utc')
                if opened > now:
                    raise ValueError('future opening')
                closed = None
                if row['status'] != 'OPEN':
                    closed = legacy_stored_stamp(row['closed_utc'], 'closed_utc')
                    if not opened <= closed <= now:
                        raise ValueError('invalid closure order')
            except (ValueError, TypeError, OverflowError):
                ledger_error = 'Ledger contains invalid or future trade timestamps'
                break
            parsed.append((row, opened, closed))
        if ledger_error:
            # Invalid snapshot has no trustworthy financial totals or temporal
            # diagnostics; no partial-prefix counters may look authoritative.
            reason = ('Individual trade risk plan is blocked'
                      if plan.approved is not True else ledger_error)
            return PortfolioDecision(False, reason, None, None, 0, 0)
        open_rows = [row for row, _, _ in parsed if row['status'] == 'OPEN']
        open_count = len(open_rows)
        monday = (now - timedelta(days=now.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        weekly_rows = [row for row, _, closed in parsed
                       if closed is not None and monday <= closed <= now
                       and row['pnl_r'] is not None]
        open_risk = weekly_pnl = math.nan
        try:
            # Keep exact native numeric operands through multiplication and
            # summation. Rounded diagnostics are not budget-comparison inputs.
            open_total = sum((Fraction(row['risk_pct']) for row in open_rows), Fraction())
            weekly_total = sum((
                Fraction() if row['status'] == 'EXPIRED' and row['pnl_r'] > 0 else
                Fraction(row['pnl_r']) * Fraction(row['risk_pct'])
                for row in weekly_rows
            ), Fraction())
            open_risk, weekly_pnl = float(open_total), float(weekly_total)
            if not math.isfinite(open_risk) or not math.isfinite(weekly_pnl):
                raise ValueError('Unrepresentable aggregate')
            if (open_total and open_risk == 0.) or (weekly_total and weekly_pnl == 0.):
                ledger_error = 'Ledger contains nonzero risk or P&L aggregates below reporting range'
        except (ValueError, OverflowError):
            ledger_error = 'Ledger contains non-finite risk or P&L aggregates'
        recent = sorted(
            [(row, closed) for row, _, closed in parsed
             if row['status'] in ('WIN', 'LOSS')],
            key=lambda item: (item[1], item[0]['id']), reverse=True,
        )[:cfg.max_consecutive_losses]
        consecutive = 0
        for row, _ in recent:
            if row['status'] != 'LOSS':
                break
            consecutive += 1
        session = session_name(now)
        session_trades = sum(opened.date() == now.date()
                             and session_name(opened) == session
                             for _, opened, _ in parsed)

        def decision(allowed, reason):
            return PortfolioDecision(
                allowed, reason,
                open_risk if ledger_error is None and math.isfinite(open_risk) else None,
                weekly_pnl if ledger_error is None and math.isfinite(weekly_pnl) else None,
                consecutive, int(session_trades),
            )
        if plan.approved is not True:
            return decision(False, "Individual trade risk plan is blocked")
        if ledger_error:
            return decision(False, ledger_error)
        if not math.isfinite(open_risk) or not math.isfinite(weekly_pnl):
            return decision(False, "Ledger contains non-finite risk or P&L aggregates")
        try:
            plan_risk = finite_number(plan.risk_pct, "Individual trade risk percentage")
        except (TypeError, ValueError):
            plan_risk = math.nan
        if isinstance(plan.risk_pct, (bool, np.bool_)) or not math.isfinite(plan_risk) or not 0 < plan_risk <= 100:
            return decision(False, "Individual trade risk percentage is invalid")
        if open_count >= cfg.max_open_trades:
            return decision(False, f"Maximum {cfg.max_open_trades} open trades reached")
        if open_total + Fraction(plan_risk) > Fraction(cfg.max_open_risk_pct):
            return decision(False, f"Open risk would exceed {cfg.max_open_risk_pct:.2f}%")
        if weekly_total <= -Fraction(cfg.max_weekly_loss_pct):
            return decision(False, f"Weekly loss limit {cfg.max_weekly_loss_pct:.2f}% reached")
        if session_trades >= cfg.max_trades_per_session:
            return decision(False, f"Maximum {cfg.max_trades_per_session} trades in {session}")
        if consecutive >= cfg.max_consecutive_losses and recent:
            last_loss = recent[0][1]
            try:
                cooling_down = now-last_loss < timedelta(hours=cfg.loss_cooldown_hours)
            except OverflowError:
                # A validated positive duration beyond timedelta's range is
                # longer than any age representable by two datetime objects.
                cooling_down = True
            if cooling_down:
                return decision(False, f"{consecutive} losses: cooldown active")
        return decision(True, "Portfolio risk limits passed")
