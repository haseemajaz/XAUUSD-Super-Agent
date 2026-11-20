"""Broker-aware, advisory-only risk controls for XAUUSD signals.

This module never places orders.  It converts a qualified signal into a
position-size recommendation and rejects trades that violate configured
limits.  Tick size/value and volume constraints should come from MT5 because
gold contract specifications differ between brokers.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict, replace
from datetime import datetime, timezone
import math
import json
from pathlib import Path
from typing import Any
from numbers import Real
from fractions import Fraction
from decimal import Decimal, localcontext, ROUND_FLOOR
import numpy as np
from broker_spec import normalize_symbol_spec
from research_statistics import finite_number
from app_paths import atomic_write_json
import app_paths
from audit_log import _thread_lock, _cross_process_lock, _unique_keys
from runtime_identity import validate_identity_digest


@dataclass(frozen=True)
class RiskConfig:
    risk_pct: float = 0.50
    max_daily_loss_pct: float = 2.0
    max_spread_price: float = 0.60
    min_rr: float = 2.0
    allowed_grades: tuple[str, ...] = ("A", "B")
    max_spread_to_stop: float = 0.20
    include_half_spread_in_risk: bool = True


@dataclass(frozen=True)
class TradePlan:
    approved: bool
    reason: str
    symbol: str
    side: str
    entry: float
    stop_loss: float
    take_profit: float
    rr: float
    lots: float
    risk_amount: float
    risk_pct: float
    grade: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _range_product_ratio(a: float, b: float, divisor: float) -> float:
    """Fallback for already-validated positive operands, rounding only the result.

    Ordinary finite arithmetic stays on its existing path. True final overflow
    returns infinity for the caller's existing fail-closed range check; a final
    nonzero value below float reporting range still rounds to zero and is blocked.
    """
    try:
        return float(Fraction(a) * Fraction(b) / Fraction(divisor))
    except OverflowError:
        return math.inf


def _round_down(value: float, step: float) -> float:
    try:
        valid = all(not isinstance(x, (bool, np.bool_)) and isinstance(x, Real)
                    and math.isfinite(float(x)) for x in (value, step))
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Volume and step must be finite real numbers") from exc
    if not valid:
        raise ValueError("Volume and step must be finite real numbers")
    if value < 0 or step <= 0:
        raise ValueError("Volume must be nonnegative and step positive")
    with localcontext() as context:
        context.prec = 1024  # Covers the full exponent span of finite floats.
        v, s = Decimal(str(value)), Decimal(str(step))
        units = (v / s).to_integral_value(rounding=ROUND_FLOOR)
        return float(units * s)


class RiskManager:
    """Creates conservative plans from already-filtered signals."""

    def __init__(
        self,
        config: RiskConfig | None = None,
        state_path: str | Path = "data/risk_state.json",
    ):
        self.config = config or RiskConfig()
        self._validate_config()
        path = Path(state_path)
        self.state_path = (path if path.is_absolute() else app_paths.PROJECT_ROOT / path).resolve()
        self._day = None
        self._day_start_equity = None
        self._state_error = None
        self._expected_account_identity = None
        self._saved_account_identity = None
        self._load_state()

    def _validate_config(self) -> None:
        cfg = self.config
        values = {
            "risk_pct": cfg.risk_pct,
            "max_daily_loss_pct": cfg.max_daily_loss_pct,
            "max_spread_price": cfg.max_spread_price,
            "min_rr": cfg.min_rr,
            "max_spread_to_stop": cfg.max_spread_to_stop,
        }
        # Preserve numeric-text configuration adapters, but never project a
        # complex value, array, boolean or temporal object into a real limit.
        numbers = {name: finite_number(value, name) for name, value in values.items()}
        if not 0 < numbers["risk_pct"] <= 100:
            raise ValueError("risk_pct must be between 0 and 100")
        if not 0 < numbers["max_daily_loss_pct"] <= 100:
            raise ValueError("max_daily_loss_pct must be between 0 and 100")
        if numbers["max_spread_price"] < 0:
            raise ValueError("max_spread_price cannot be negative")
        if numbers["min_rr"] <= 0:
            raise ValueError("min_rr must be positive")
        if numbers["max_spread_to_stop"] <= 0:
            raise ValueError("max_spread_to_stop must be positive")
        if (
            not isinstance(cfg.allowed_grades, (tuple, list))
            or not cfg.allowed_grades
            or any(not isinstance(grade, str) or not grade.strip() for grade in cfg.allowed_grades)
        ):
            raise ValueError("allowed_grades cannot be empty")
        if not isinstance(cfg.include_half_spread_in_risk, bool):
            raise ValueError("include_half_spread_in_risk must be boolean")
        self.config = replace(cfg, **numbers, allowed_grades=tuple(cfg.allowed_grades))

    def _load_state(self, *, check_identity=True) -> None:
        self._state_error = None
        self._saved_account_identity = None
        try:
            data = json.loads(self.state_path.read_text(), object_pairs_hook=_unique_keys)
            if not isinstance(data, dict):
                raise ValueError("Daily-risk state must be an object")
            owner = data.get("account_identity_sha256")
            if owner is not None:
                owner = validate_identity_digest(owner)
            self._saved_account_identity = owner
            if check_identity and (
                owner != self._expected_account_identity
                or (owner is not None and self._expected_account_identity is None)
            ):
                raise ValueError("Daily-risk state ownership is missing or does not match the account")
            self._day = datetime.fromisoformat(data["day"]).date()
            if isinstance(data["day_start_equity"], bool):
                raise ValueError("Daily-risk anchor cannot be boolean")
            self._day_start_equity = finite_number(data["day_start_equity"], "Saved day-start equity")
            if not math.isfinite(self._day_start_equity) or self._day_start_equity <= 0:
                raise ValueError("invalid saved day-start equity")
            if self._day > datetime.now(timezone.utc).date():
                raise ValueError("saved risk day is in the future")
        except FileNotFoundError:
            self._day = None
            self._day_start_equity = None
            if check_identity and self._expected_account_identity is not None:
                self._state_error = "Owned daily-risk state is missing; verified recovery is required"
        except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
            self._day = None
            self._day_start_equity = None
            self._state_error = f"Persisted daily-risk state is unavailable or invalid: {exc}"

    def bind_account_identity(self, identity, equity, *, allow_legacy=False, allow_initialize=True):
        identity = validate_identity_digest(identity)
        if not isinstance(allow_legacy, bool) or not isinstance(allow_initialize, bool):
            raise ValueError("Identity adoption/initialization flags must be boolean")
        equity = finite_number(equity, "Account equity")
        if equity <= 0:
            raise ValueError("Account equity must be finite and positive")
        with _thread_lock(self.state_path), _cross_process_lock(self.state_path):
            exists = self.state_path.exists()
            self._load_state(check_identity=False)
            if self._state_error:
                raise ValueError(self._state_error)
            owner = self._saved_account_identity
            if owner is not None and owner != identity:
                raise ValueError("Daily-risk anchor belongs to a different account")
            if exists and owner is None and not allow_legacy:
                raise ValueError("Legacy risk anchor requires explicit account adoption")
            if not exists and not allow_initialize:
                raise ValueError("Risk anchor is missing for an existing profile; verified recovery required")
            previous = self._expected_account_identity, self._saved_account_identity
            self._expected_account_identity = self._saved_account_identity = identity
            try:
                if self._day is None:
                    self._update_day_anchor(equity)
                elif owner is None:
                    # Preserve the prior anchor/day rather than reset loss history.
                    self._save_state()
            except BaseException:
                self._expected_account_identity, self._saved_account_identity = previous
                raise

    def _anchor_for(self, equity):
        # Refresh under a shared thread/process lock: two instances loaded
        # before the first write must not establish different anchors.
        with _thread_lock(self.state_path), _cross_process_lock(self.state_path):
            self._load_state()
            if self._state_error:
                return None, self._state_error
            self._update_day_anchor(equity)
            return self._day_start_equity, None

    def _save_state(self) -> None:
        atomic_write_json(self.state_path, {
            "day": self._day.isoformat(),
            "day_start_equity": self._day_start_equity,
            "updated_utc": datetime.now(timezone.utc).isoformat(),
            **({"account_identity_sha256": self._expected_account_identity}
               if self._expected_account_identity is not None else {}),
        })

    def _update_day_anchor(self, equity: float) -> None:
        today = datetime.now(timezone.utc).date()
        if self._day != today or self._day_start_equity is None:
            previous = self._day, self._day_start_equity
            self._day = today
            self._day_start_equity = equity
            try:
                self._save_state()
            except BaseException:
                # A failed durable write must not let the next cycle bypass
                # persistence just because this instance has an in-memory anchor.
                self._day, self._day_start_equity = previous
                raise

    def build_plan(
        self,
        pattern,
        *,
        symbol: str,
        equity: float,
        spread: float,
        symbol_spec: dict[str, Any] | None,
    ) -> TradePlan:
        grade = str(getattr(pattern, "_grade", "?"))
        side = str(getattr(pattern, "signal", "WATCH"))
        entry = stop = target = rr = 0.0

        def reject(reason: str) -> TradePlan:
            return TradePlan(False, reason, symbol, side, entry, stop, target,
                             rr, 0.0, 0.0, 0.0, grade)

        if not isinstance(symbol, str) or not symbol.strip():
            symbol = ""
            return reject("Missing or invalid symbol")
        values = {
            "entry": getattr(pattern, "entry", None),
            "stop": getattr(pattern, "stop_loss", None),
            "target": getattr(pattern, "take_profit", None),
            "equity": equity, "spread": spread,
        }
        parsed = {}
        for name, value in values.items():
            if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
                return reject(f"Invalid numeric {name}: require a real number")
            try:
                parsed[name] = float(value)
            except (TypeError, ValueError, OverflowError):
                return reject(f"Invalid numeric {name}: exceeds finite real range")
            if not math.isfinite(parsed[name]):
                return reject(f"Non-finite account, spread, or trade level: {name}")
        entry, stop, target = parsed["entry"], parsed["stop"], parsed["target"]
        equity, spread = parsed["equity"], parsed["spread"]
        if min(entry, stop, target) <= 0:
            return reject("Trade prices must be positive")
        if equity <= 0:
            return reject("Missing or invalid account equity")
        if spread < 0:
            return reject("Spread cannot be negative")
        if side == "BUY" and not (stop < entry < target):
            return reject("Invalid BUY geometry: require SL < entry < TP")
        if side == "SELL" and not (target < entry < stop):
            return reject("Invalid SELL geometry: require TP < entry < SL")
        if side not in ("BUY", "SELL"):
            return reject("Signal is not directional")
        rr = abs(target - entry) / abs(entry - stop)
        if not math.isfinite(rr):
            rr = 0.0
            return reject("Non-finite derived R:R")
        anchor, state_error = self._anchor_for(equity)
        if state_error:
            return reject(state_error)

        drawdown_pct = max(
            0.0,
            (anchor - equity) / anchor * 100,
        )
        if drawdown_pct >= self.config.max_daily_loss_pct:
            return reject(
                f"Daily equity loss {drawdown_pct:.2f}% reached the "
                f"{self.config.max_daily_loss_pct:.2f}% limit"
            )
        if grade not in self.config.allowed_grades:
            return reject(f"Grade {grade} is below the allowed threshold")
        if side not in ("BUY", "SELL"):
            return reject("Signal is not directional")
        if spread > self.config.max_spread_price:
            return reject(
                f"Spread {spread:.2f} exceeds maximum "
                f"{self.config.max_spread_price:.2f}"
            )
        if side == "BUY" and not (stop < entry < target):
            return reject("Invalid BUY geometry: require SL < entry < TP")
        if side == "SELL" and not (target < entry < stop):
            return reject("Invalid SELL geometry: require TP < entry < SL")
        if rr < self.config.min_rr:
            return reject(f"R:R {rr:.2f} is below minimum {self.config.min_rr:.2f}")
        if not symbol_spec:
            return reject("Broker symbol specification unavailable")

        try:
            spec = normalize_symbol_spec(symbol_spec)
        except (ValueError, TypeError, OverflowError) as exc:
            return reject(str(exc))
        if "symbol" in spec and spec["symbol"] != symbol:
            return reject("Broker specification symbol does not match plan symbol")
        tick_size = spec["trade_tick_size"]
        tick_value = spec.get("trade_tick_value_loss", 0) or spec["trade_tick_value"]
        volume_min, volume_max, volume_step = (spec[name] for name in ("volume_min", "volume_max", "volume_step"))
        point = spec.get("point", 0)
        stops_level = spec.get("trade_stops_level", 0)
        volume_limit = spec.get("volume_limit", 0)

        def on_tick_grid(value: float) -> bool:
            with localcontext() as context:
                context.prec = 1024
                units = Decimal(str(value)) / Decimal(str(tick_size))
                return abs(units - units.to_integral_value()) <= Decimal("0.000001")

        if not all(on_tick_grid(value) for value in (entry, stop, target)):
            return reject("Entry, stop, or target is not aligned to broker tick size")

        risk_budget = equity * (self.config.risk_pct / 100)
        if not math.isfinite(risk_budget) or risk_budget <= 0:
            risk_budget = _range_product_ratio(equity, self.config.risk_pct, 100.)
        if not math.isfinite(risk_budget) or risk_budget <= 0:
            return reject("Invalid derived risk budget")
        stop_distance = abs(entry - stop)
        if spread / stop_distance > self.config.max_spread_to_stop:
            return reject(
                f"Spread is {spread / stop_distance:.1%} of stop distance; "
                f"limit is {self.config.max_spread_to_stop:.1%}"
            )
        minimum_stop_distance = max(0.0, stops_level * point)
        executable_entry = (
            entry + spread / 2 if side == "BUY" else entry - spread / 2
        )
        executable_geometry = (
            stop < executable_entry < target
            if side == "BUY"
            else target < executable_entry < stop
        )
        if not math.isfinite(minimum_stop_distance) or not math.isfinite(executable_entry):
            return reject("Non-finite derived broker distance or executable entry")
        if not executable_geometry:
            return reject("Spread makes executable entry geometry invalid")
        executable_stop_distance = abs(executable_entry - stop)
        executable_target_distance = abs(target - executable_entry)
        if minimum_stop_distance and (
            executable_stop_distance < minimum_stop_distance
            or executable_target_distance < minimum_stop_distance
        ):
            return reject(
                f"SL/TP distance is below broker minimum "
                f"{minimum_stop_distance:g}"
            )
        effective_stop_distance = (
            executable_stop_distance
            if self.config.include_half_spread_in_risk
            else stop_distance
        )
        risk_per_lot = effective_stop_distance / tick_size * tick_value
        if not math.isfinite(risk_per_lot) or risk_per_lot <= 0:
            risk_per_lot = _range_product_ratio(effective_stop_distance, tick_value, tick_size)
        if not math.isfinite(risk_per_lot) or risk_per_lot <= 0:
            return reject("Invalid derived stop risk or tick value")

        raw_lots = risk_budget / risk_per_lot
        broker_max = min(
            volume_max,
            volume_limit if volume_limit > 0 else volume_max,
        )
        if math.isinf(raw_lots) and raw_lots > 0:
            # Cap the exact quotient before float conversion. An unbounded
            # quotient is not the submitted advisory volume.
            raw_lots = float(min(Fraction(risk_budget) / Fraction(risk_per_lot),
                                 Fraction(broker_max)))
        if not math.isfinite(raw_lots) or raw_lots <= 0:
            return reject("Invalid derived lot count")
        lots = _round_down(min(raw_lots, broker_max), volume_step)
        if lots < volume_min:
            return reject(
                f"Minimum lot {volume_min:g} would exceed the "
                f"{self.config.risk_pct:.2f}% risk budget"
            )

        actual_risk = lots * risk_per_lot
        actual_pct = actual_risk / equity * 100
        if math.isfinite(actual_risk) and actual_risk > 0 and (not math.isfinite(actual_pct) or actual_pct <= 0):
            actual_pct = _range_product_ratio(actual_risk, 100., equity)
        if not all(math.isfinite(value) and value > 0 for value in (lots, actual_risk, actual_pct)):
            return reject("Invalid derived advisory risk")
        if actual_risk > risk_budget:
            return reject("Rounded lot would exceed risk budget")
        return TradePlan(
            True,
            "Qualified advisory plan; manual confirmation required",
            symbol,
            side,
            entry,
            stop,
            target,
            rr,
            lots,
            actual_risk,
            actual_pct,
            grade,
        )


def format_trade_plan(plan: TradePlan) -> str:
    if not plan.approved:
        return f"RISK GATE: BLOCKED — {plan.reason}"
    return (
        f"RISK PLAN: {plan.side} {plan.lots:g} lots | "
        f"risk ${plan.risk_amount:.2f} ({plan.risk_pct:.3f}%) | "
        f"R:R {plan.rr:.1f} | MANUAL/PAPER ONLY"
    )