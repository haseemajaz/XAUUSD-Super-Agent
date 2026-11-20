"""Chronological event backtester with point-in-time entries and trading costs.

The default behaviour remains compatible with earlier releases.  Research
work should prefer ``entry_level_mode="structural"`` so a next-bar fill does
not silently move the setup's invalidation and target levels with the fill.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict, replace, is_dataclass
import copy
from decimal import Decimal, localcontext
from typing import Callable
import math
import pandas as pd
from research_statistics import finite_values, finite_sum, finite_mean, drawdown, profit_factor, integer
from research_geometry import real_number


@dataclass(frozen=True)
class BacktestConfig:
    warmup_bars: int = 250
    max_hold_bars: int = 48
    min_confidence: float = 72.0
    min_calibrated_probability: float = 0.0
    spread: float = 0.30
    slippage: float = 0.05
    commission_per_lot_per_side: float = 0.0
    lot_size: float = 0.01
    contract_size: float = 100.0
    allow_overlap: bool = False
    conservative_same_bar: bool = True
    same_bar_policy: str = "conservative"
    entry_level_mode: str = "rebased"
    spread_column: str | None = None
    calibration_probability_mode: str = "point"
    selection_metric: str = "confidence"
    censor_incomplete_horizon: bool = True
    min_calibration_samples: int = 20


@dataclass
class EventTrade:
    signal_time: object
    entry_time: object
    exit_time: object
    side: str
    pattern: str
    confidence: float
    calibrated_probability: float | None
    entry: float
    stop_loss: float
    take_profit: float
    exit_price: float | None
    exit_reason: str
    holding_bars: int
    pnl_cash: float | None
    pnl_r: float | None
    spread_paid: float = 0.0
    slippage_paid: float = 0.0
    mae_r: float = 0.0
    mfe_r: float = 0.0
    timeframe: str = ""
    calibration_scope: str = ""
    calibrated_probability_point: float | None = None
    calibration_lower_bound: float | None = None
    calibration_sample_count: int = 0

    def to_dict(self):
        return asdict(self)


def _required_columns(df):
    """Capture and normalize owned execution data before callbacks can run."""
    if not isinstance(df, pd.DataFrame):
        raise ValueError("OHLC must be a DataFrame")
    if not df.columns.is_unique:
        raise ValueError("OHLC columns must be unique")
    if not isinstance(df.index, pd.DatetimeIndex):
        raise ValueError("OHLC index must be a DatetimeIndex")
    if df.index.tz is None or df.index.hasnans:
        raise ValueError("OHLC index must be timezone-aware and contain no NaT")
    required = ["Open", "High", "Low", "Close"]
    missing = set(required).difference(df.columns)
    if missing:
        raise ValueError(f"Missing OHLC columns: {sorted(missing)}")
    if not df.index.is_monotonic_increasing or df.index.has_duplicates:
        raise ValueError("OHLC index must be unique and chronological")
    out = df.copy(deep=True)
    out.index = df.index.copy(deep=True)
    values = df[required].apply(lambda column: column.map(
        lambda value: real_number(value, "OHLC price")))
    if (values <= 0).any().any():
        raise ValueError("OHLC contains nonpositive prices")
    invalid = (values["High"] < values[["Open", "Low", "Close"]].max(axis=1)) | (
        values["Low"] > values[["Open", "High", "Close"]].min(axis=1))
    if invalid.any():
        raise ValueError("OHLC contains invalid high/low geometry")
    for name in required:
        out[name] = values[name]
    return out


def _validated_config(cfg):
    """Validate every mode eagerly and retain normalized arithmetic operands."""
    if not isinstance(cfg, BacktestConfig):
        raise ValueError("config must be a BacktestConfig")
    updates = {}
    for name in ("spread", "slippage", "commission_per_lot_per_side",
                 "lot_size", "contract_size", "min_confidence",
                 "min_calibrated_probability"):
        value = real_number(getattr(cfg, name), name)
        minimum_positive = name in {"lot_size", "contract_size"}
        maximum = 100 if name == "min_confidence" else 1 if name == "min_calibrated_probability" else math.inf
        if value < 0 or (minimum_positive and value == 0) or value > maximum:
            raise ValueError(f"{name} outside valid range")
        updates[name] = value
    for name in ("warmup_bars", "max_hold_bars", "min_calibration_samples"):
        updates[name] = integer(getattr(cfg, name), name,
                                0 if name == "min_calibration_samples" else 1)
    for name in ("allow_overlap", "conservative_same_bar", "censor_incomplete_horizon"):
        if type(getattr(cfg, name)) is not bool:
            raise ValueError(f"{name} must be a boolean")
    for name, modes in {
        "entry_level_mode": {"rebased", "structural"},
        "same_bar_policy": {"conservative", "optimistic", "skip"},
        "selection_metric": {"confidence", "calibrated_ev"},
        "calibration_probability_mode": {"point", "lower_bound"},
    }.items():
        value = getattr(cfg, name)
        if not isinstance(value, str) or value not in modes:
            raise ValueError(f"Invalid {name}")
    if cfg.spread_column is not None and (not isinstance(cfg.spread_column, str) or not cfg.spread_column):
        raise ValueError("spread_column must be a nonempty string or None")
    return replace(cfg, **updates)


def _candidate_snapshot(pattern):
    """Do not repair wrong-sided source plans by taking absolute distances."""
    try:
        if pattern.signal not in ("BUY", "SELL"):
            return None
        result = copy.deepcopy(pattern)
        values = {name: real_number(getattr(pattern, name), name)
                  for name in ("entry", "stop_loss", "take_profit", "confidence")}
        if is_dataclass(result):
            result = replace(result, **values)
        elif isinstance(result, tuple) and hasattr(result, "_replace"):
            result = result._replace(**values)
        else:
            for name, value in values.items():
                setattr(result, name, value)
        entry, stop, target = result.entry, result.stop_loss, result.take_profit
        if min(entry, stop, target) <= 0 or not 0 <= result.confidence <= 100:
            return None
        valid = stop < entry < target if result.signal == "BUY" else target < entry < stop
        if not valid or not math.isfinite(abs(target-entry)/abs(entry-stop)):
            return None
        return result
    except (AttributeError, TypeError, ValueError, OverflowError):
        return None


class EventBacktester:
    def __init__(self, config: BacktestConfig | None = None, calibrator=None):
        self.config = _validated_config(BacktestConfig() if config is None else config)
        self.calibrator = calibrator

    def _select(self, patterns):
        eligible = []
        for raw_pattern in patterns:
            pattern = _candidate_snapshot(raw_pattern)
            if pattern is None:
                continue
            if float(pattern.confidence) < self.config.min_confidence:
                continue
            calibrated = None
            point_probability = None
            lower_bound = None
            estimate = None
            if self.calibrator is not None:
                mode = self.config.calibration_probability_mode
                if mode not in {"point", "lower_bound"}:
                    raise ValueError(
                        "calibration_probability_mode must be point or lower_bound"
                    )
                if hasattr(self.calibrator, "predict_pattern_estimate"):
                    estimate = self.calibrator.predict_pattern_estimate(pattern)
                elif hasattr(self.calibrator, "predict_estimate"):
                    estimate = self.calibrator.predict_estimate(
                        pattern.confidence
                    )
                if estimate is not None:
                    try:
                        point_probability = real_number(estimate.probability, "calibrated point probability")
                        raw_lower = estimate.lower_bound
                        lower_bound = (None if raw_lower is None else
                            real_number(raw_lower, "calibration lower bound"))
                        sample_count = estimate.total
                    except AttributeError as exc:
                        raise ValueError("Incomplete calibration estimate") from exc
                    if mode == "lower_bound" and lower_bound is None:
                        raise ValueError("Lower-bound mode requires an uncertainty estimate")
                    if lower_bound is not None and not 0 <= lower_bound <= point_probability:
                        raise ValueError("Calibration lower bound contradicts point probability")
                    if hasattr(estimate, "upper_bound"):
                        upper = real_number(estimate.upper_bound, "calibration upper bound")
                        if not point_probability <= upper <= 1:
                            raise ValueError("Calibration upper bound contradicts point probability")
                    if hasattr(estimate, "wins") and (
                            type(estimate.wins) is not int or type(sample_count) is not int
                            or not 0 <= estimate.wins <= sample_count):
                        raise ValueError("Invalid calibration win count")
                    calibrated = lower_bound if mode == "lower_bound" else point_probability
                else:
                    if mode == "lower_bound":
                        raise ValueError("Lower-bound mode requires an uncertainty estimate")
                    calibrated = (
                        self.calibrator.predict_pattern(pattern)
                        if hasattr(self.calibrator, "predict_pattern")
                        else self.calibrator.predict(pattern.confidence)
                    )
                    point_probability = calibrated
                    sample_count = (self.calibrator.sample_count(pattern)
                        if hasattr(self.calibrator, "sample_count") else 0)
                # An attached provider must supply real evidence, never None.
                point_probability = real_number(point_probability, "calibrated point probability")
                calibrated = real_number(calibrated, "calibrated probability")
                if not 0 <= point_probability <= 1 or not 0 <= calibrated <= 1:
                    raise ValueError("Invalid calibrated probability")
            else:
                sample_count = 0
            if type(sample_count) is not int or sample_count < 0:
                raise ValueError("Invalid calibration evidence count")
            if self.calibrator is not None and sample_count < self.config.min_calibration_samples:
                continue
            if self.calibrator is None and self.config.min_calibrated_probability > 0:
                continue
            if (
                calibrated is not None
                and calibrated < self.config.min_calibrated_probability
            ):
                continue
            rank_score = float(pattern.confidence)
            if (
                self.config.selection_metric == "calibrated_ev"
                and calibrated is not None
            ):
                risk = abs(
                    float(pattern.entry) - float(pattern.stop_loss)
                )
                reward = abs(
                    float(pattern.take_profit) - float(pattern.entry)
                )
                if risk <= 0:
                    continue
                # Keep the existing nominal-EV proxy and clamp policy, but
                # never let Infinity/NaN choose a candidate by input order.
                with localcontext() as context:
                    context.prec = 3000
                    D = Decimal.from_float
                    cost_r = (D(self.config.spread) + 2*D(self.config.slippage)) / D(risk)
                    net_reward = max(Decimal(0), D(reward)/D(risk)-cost_r)
                    net_loss = 1 + cost_r
                    probability = D(calibrated)
                    rank_score = probability*net_reward-(1-probability)*net_loss
            elif self.config.selection_metric not in {
                "confidence", "calibrated_ev"
            }:
                raise ValueError(
                    "selection_metric must be confidence or calibrated_ev"
                )
            eligible.append((
                pattern, calibrated, rank_score, point_probability,
                lower_bound, sample_count,
            ))
        if not eligible:
            return None, None, None, None, 0
        pattern, calibrated, _, point, lower, sample_count = max(
            eligible, key=lambda item: item[2]
        )
        return pattern, calibrated, point, lower, sample_count

    def run(
        self,
        df: pd.DataFrame,
        signal_fn: Callable,
        *,
        signal_start: int | None = None,
        signal_end: int | None = None,
    ) -> list[EventTrade]:
        """Call ``signal_fn(history)`` at close and enter at the next open.

        ``signal_start``/``signal_end`` restrict *decision* bars while retaining
        all earlier rows as indicator warm-up.  This is required for honest
        walk-forward testing; slicing a test fold by itself discards the past
        context available at the boundary.
        """
        df = _required_columns(df)
        cfg = self.config
        if signal_start is not None:
            signal_start = integer(signal_start, "signal_start", 0)
        if signal_end is not None:
            signal_end = integer(signal_end, "signal_end", 0)
        trades = []
        first_signal = max(
            cfg.warmup_bars - 1,
            cfg.warmup_bars - 1 if signal_start is None else int(signal_start),
        )
        next_available = first_signal
        last_signal_index = len(df) - 2
        if signal_end is not None:
            last_signal_index = min(last_signal_index, int(signal_end))

        for signal_i in range(first_signal, last_signal_index + 1):
            if not cfg.allow_overlap and signal_i < next_available:
                continue
            history = df.iloc[:signal_i + 1].copy(deep=True)
            history.index = history.index.copy(deep=True)
            pattern, calibrated, point, lower, sample_count = self._select(
                signal_fn(history)
            )
            if pattern is None:
                continue
            simulated = self._simulate_trade(
                df, signal_i, pattern, calibrated, point, lower, sample_count
            )
            if simulated is None:
                continue
            trade, exit_i = simulated
            trades.append(trade)
            if not cfg.allow_overlap:
                next_available = exit_i + 1
        return trades

    def _simulate_trade(
        self, df, signal_i, pattern, calibrated, point_probability,
        lower_bound, calibration_sample_count,
    ):
        cfg = self.config
        entry_i = signal_i + 1
        side = pattern.signal
        mid_open = float(df["Open"].iloc[entry_i])
        original_risk = abs(float(pattern.entry) - float(pattern.stop_loss))
        original_reward = abs(float(pattern.take_profit) - float(pattern.entry))
        if original_risk <= 0 or original_reward <= 0:
            raise ValueError(f"Invalid levels for pattern {pattern.name}")

        spread = self._spread_at(df, entry_i)
        if side == "BUY":
            entry = finite_sum((mid_open, spread / 2, cfg.slippage))
            stop = (
                float(pattern.stop_loss)
                if cfg.entry_level_mode == "structural"
                else mid_open - original_risk
            )
            target = (
                float(pattern.take_profit)
                if cfg.entry_level_mode == "structural"
                else mid_open + original_reward
            )
            if not stop < entry < target:
                return None
        else:
            entry = finite_sum((mid_open, -spread / 2, -cfg.slippage))
            stop = (
                float(pattern.stop_loss)
                if cfg.entry_level_mode == "structural"
                else mid_open + original_risk
            )
            target = (
                float(pattern.take_profit)
                if cfg.entry_level_mode == "structural"
                else mid_open - original_reward
            )
            if not target < entry < stop:
                return None

        planned_risk = abs(entry - stop)
        if planned_risk <= 0:
            return None

        if not all(math.isfinite(value) and value > 0 for value in (entry, stop, target)):
            raise ValueError("Trade geometry exceeds finite price range")

        last_i = min(len(df) - 1, entry_i + cfg.max_hold_bars - 1)
        full_horizon_end = entry_i + cfg.max_hold_bars - 1
        exit_i = last_i
        reason = "TIME"
        exit_mid = float(df["Close"].iloc[last_i])

        most_adverse = 0.0
        most_favorable = 0.0
        for i in range(entry_i, last_i + 1):
            row = df.iloc[i]
            opn, high, low = map(float, (row["Open"], row["High"], row["Low"]))
            if side == "BUY":
                most_adverse = min(most_adverse, opn - entry)
                most_favorable = max(most_favorable, opn - entry)
                if opn <= stop:
                    exit_mid, reason, exit_i = opn, "STOP_GAP", i
                    break
                if opn >= target:
                    exit_mid, reason, exit_i = opn, "TARGET_GAP", i
                    break
                most_adverse = min(most_adverse, low - entry)
                most_favorable = max(most_favorable, high - entry)
                hit_stop, hit_target = low <= stop, high >= target
            else:
                most_adverse = min(most_adverse, entry - opn)
                most_favorable = max(most_favorable, entry - opn)
                if opn >= stop:
                    exit_mid, reason, exit_i = opn, "STOP_GAP", i
                    break
                if opn <= target:
                    exit_mid, reason, exit_i = opn, "TARGET_GAP", i
                    break
                most_adverse = min(most_adverse, entry - high)
                most_favorable = max(most_favorable, entry - low)
                hit_stop, hit_target = high >= stop, low <= target

            if hit_stop and hit_target:
                policy = cfg.same_bar_policy
                # Preserve the legacy switch when callers did not explicitly
                # choose the new policy.
                if policy == "conservative" and not cfg.conservative_same_bar:
                    policy = "optimistic"
                if policy == "skip":
                    exit_mid = None
                    reason = "AMBIGUOUS_SAME_BAR"
                    exit_i = i
                    break
                exit_mid = stop if policy == "conservative" else target
                reason = (
                    "STOP_SAME_BAR"
                    if policy == "conservative"
                    else "TARGET_SAME_BAR"
                )
                exit_i = i
                break
            if hit_stop:
                exit_mid, reason, exit_i = stop, "STOP", i
                break
            if hit_target:
                exit_mid, reason, exit_i = target, "TARGET", i
                break

        if (
            reason == "TIME"
            and cfg.censor_incomplete_horizon
            and last_i < full_horizon_end
        ):
            exit_mid = None
            reason = "DATA_END"

        if not all(math.isfinite(value) for value in (
                abs(most_adverse) / planned_risk, most_favorable / planned_risk)):
            raise ValueError("Trade excursion exceeds finite evidence precision")
        exit_spread = self._spread_at(df, exit_i)
        if exit_mid is None:
            return EventTrade(
                signal_time=df.index[signal_i],
                entry_time=df.index[entry_i],
                exit_time=df.index[exit_i],
                side=side,
                pattern=pattern.name,
                confidence=float(pattern.confidence),
                calibrated_probability=calibrated,
                entry=entry,
                stop_loss=stop,
                take_profit=target,
                exit_price=None,
                exit_reason=reason,
                holding_bars=exit_i - entry_i + 1,
                pnl_cash=None,
                pnl_r=None,
                spread_paid=spread / 2,
                slippage_paid=cfg.slippage,
                mae_r=abs(most_adverse) / planned_risk,
                mfe_r=most_favorable / planned_risk,
                timeframe=str(getattr(pattern, "timeframe", "")),
                calibration_scope=(
                    self.calibrator.model_scope(pattern)
                    if self.calibrator is not None
                    and hasattr(self.calibrator, "model_scope")
                    else ""
                ),
                calibrated_probability_point=point_probability,
                calibration_lower_bound=lower_bound,
                calibration_sample_count=calibration_sample_count,
            ), exit_i
        if side == "BUY":
            exit_price = finite_sum((exit_mid, -exit_spread / 2, -cfg.slippage))
            if reason.startswith("TARGET"):
                # A sell-limit target cannot fill below its limit price.
                exit_price = max(target, exit_price)
        else:
            exit_price = finite_sum((exit_mid, exit_spread / 2, cfg.slippage))
            if reason.startswith("TARGET"):
                # A buy-limit target cannot fill above its limit price.
                exit_price = min(target, exit_price)

        if not math.isfinite(exit_price) or exit_price <= 0:
            raise ValueError("Executable exit price must be finite and positive")
        # Exact float operands avoid intermediate product overflow/underflow.
        # R is derived before converting cash back to binary64.
        with localcontext() as context:
            context.prec = 3000
            D = Decimal.from_float
            exact_gross = D(exit_price) - D(entry) if side == "BUY" else D(entry) - D(exit_price)
            exact_cash = (exact_gross * D(cfg.contract_size)
                          - 2 * D(cfg.commission_per_lot_per_side)) * D(cfg.lot_size)
            exact_risk_cash = D(planned_risk) * D(cfg.contract_size) * D(cfg.lot_size)
            pnl_cash = float(exact_cash)
            exact_r = exact_cash / exact_risk_cash
            pnl_r = float(exact_r)
            if not math.isfinite(pnl_cash) or (pnl_cash == 0 and exact_cash != 0) or not math.isfinite(pnl_r) or (pnl_r == 0 and exact_r != 0):
                raise ValueError("Trade outcome exceeds finite evidence precision")
        return EventTrade(
            signal_time=df.index[signal_i],
            entry_time=df.index[entry_i],
            exit_time=df.index[exit_i],
            side=side,
            pattern=pattern.name,
            confidence=float(pattern.confidence),
            calibrated_probability=calibrated,
            entry=entry,
            stop_loss=stop,
            take_profit=target,
            exit_price=exit_price,
            exit_reason=reason,
            holding_bars=exit_i - entry_i + 1,
            pnl_cash=pnl_cash,
            pnl_r=pnl_r,
            spread_paid=finite_mean((spread, exit_spread)),
            slippage_paid=finite_sum((cfg.slippage, cfg.slippage)),
            mae_r=abs(most_adverse) / planned_risk,
            mfe_r=most_favorable / planned_risk,
            timeframe=str(getattr(pattern, "timeframe", "")),
            calibration_scope=(
                self.calibrator.model_scope(pattern)
                if self.calibrator is not None
                and hasattr(self.calibrator, "model_scope")
                else ""
            ),
            calibrated_probability_point=point_probability,
            calibration_lower_bound=lower_bound,
            calibration_sample_count=calibration_sample_count,
        ), exit_i

    def _spread_at(self, df: pd.DataFrame, index: int) -> float:
        """Return the full bid/ask spread known for a bar, or the fallback."""
        column = self.config.spread_column
        if column and column in df.columns:
            try:
                value = real_number(df[column].iloc[index], "bar spread")
                if math.isfinite(value) and value >= 0:
                    return value
            except (TypeError, ValueError):
                raise ValueError(
                    f"Invalid spread value in {column} at row {index}"
                )
            raise ValueError(
                f"Invalid spread value in {column} at row {index}"
            )
        return float(self.config.spread)


def summarize(trades: list[EventTrade]) -> dict:
    censored_reasons = {"AMBIGUOUS_SAME_BAR", "DATA_END"}
    for trade in trades:
        if trade.pnl_r is None and trade.exit_reason not in censored_reasons:
            raise ValueError("Non-censored trade is missing its outcome")
        if trade.pnl_r is not None and trade.exit_reason in censored_reasons:
            raise ValueError("Censored trade must not carry a resolved outcome")
    pnl = finite_values(t.pnl_r for t in trades if t.pnl_r is not None)
    wins = [x for x in pnl if x > 0]
    losses = [x for x in pnl if x <= 0]
    total = finite_sum(pnl)
    mean = finite_mean(pnl) if pnl else 0.0
    factor = profit_factor(pnl)
    max_dd = drawdown(pnl)
    return {
        "trades": len(pnl),
        "all_records": len(trades),
        "ambiguous": sum(
            t.exit_reason == "AMBIGUOUS_SAME_BAR" for t in trades
        ),
        "censored": sum(
            t.exit_reason in {"AMBIGUOUS_SAME_BAR", "DATA_END"}
            for t in trades
        ),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": round(len(wins) / len(pnl) * 100, 3) if pnl else 0,
        "expectancy_r": round(mean, 6),
        "profit_factor": (
            round(factor, 6) if factor is not None else None
        ),
        "total_r": round(total, 6),
        "max_drawdown_r": round(max_dd, 6),
    }