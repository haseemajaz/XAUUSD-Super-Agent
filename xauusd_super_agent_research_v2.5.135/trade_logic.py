"""Transparent, advisory-only trade qualification for XAUUSD research.

This module deliberately separates an evidence score from a probability.
Only an out-of-sample calibrated probability may be used in expected-value
math; detector confidence is never relabelled as a win probability.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
import math


@dataclass(frozen=True)
class TradeLogicDecision:
    status: str
    side: str
    evidence_score: float
    calibrated_probability: float | None
    breakeven_probability: float | None
    expected_value_r: float | None
    net_reward_r: float
    net_loss_r: float
    blockers: tuple[str, ...]
    warnings: tuple[str, ...]
    checks: tuple[dict, ...]

    def to_dict(self) -> dict:
        return asdict(self)


def evaluate_trade_logic(
    pattern,
    *,
    vote_result=None,
    news_decision=None,
    session: dict | None = None,
    volatility: dict | None = None,
    mtf: dict | None = None,
    spread: float = 0.0,
    slippage_per_side: float = 0.0,
    atr: float = 0.0,
    calibrated_probability: float | None = None,
    calibrated_probability_lower_bound: float | None = None,
    min_rr: float = 1.5,
    min_expected_value_r: float = 0.05,
    require_calibration: bool = True,
    data_age_seconds: float | None = None,
    max_data_age_seconds: float = 30.0,
    signal_age_seconds: float | None = None,
    max_signal_age_seconds: float | None = None,
    bar_closed: bool | None = None,
    max_round_trip_cost_r: float = 0.35,
    calibration_samples: int | None = None,
    min_calibration_samples: int = 30,
) -> TradeLogicDecision:
    """Evaluate hard vetoes, independent evidence and cost-adjusted EV.

    The function does not size a position and cannot place an order.
    """
    session = session or {}
    volatility = volatility or {}
    mtf = mtf or {}
    side = str(getattr(pattern, "signal", "WATCH"))
    entry = _finite(getattr(pattern, "entry", math.nan))
    stop = _finite(getattr(pattern, "stop_loss", math.nan))
    target = _finite(getattr(pattern, "take_profit", math.nan))
    distance = abs(entry - stop) if all(map(math.isfinite, (entry, stop))) else 0.0
    reward = abs(target - entry) if all(map(math.isfinite, (target, entry))) else 0.0
    rr = reward / distance if distance > 0 else 0.0
    try:
        spread_value = float(spread)
        slippage_value = float(slippage_per_side)
        atr_value = float(atr)
    except (TypeError, ValueError):
        spread_value = slippage_value = atr_value = math.nan
    valid_cost_inputs = (
        math.isfinite(spread_value) and spread_value >= 0
        and math.isfinite(slippage_value) and slippage_value >= 0
        and math.isfinite(atr_value) and atr_value >= 0
    )
    safe_spread = spread_value if math.isfinite(spread_value) and spread_value >= 0 else 0.0
    safe_slippage = slippage_value if math.isfinite(slippage_value) and slippage_value >= 0 else 0.0
    safe_atr = atr_value if math.isfinite(atr_value) and atr_value >= 0 else 0.0
    round_trip_cost = safe_spread + 2 * safe_slippage
    cost_r = round_trip_cost / distance if distance > 0 else math.inf
    net_reward_r = max(0.0, rr - cost_r)
    net_loss_r = 1.0 + cost_r if math.isfinite(cost_r) else math.inf
    checks: list[dict] = []
    blockers: list[str] = []
    warnings: list[str] = []

    def check(name: str, passed: bool, failure: str, hard: bool = True) -> None:
        checks.append({"name": name, "passed": bool(passed), "reason": "" if passed else failure})
        if not passed:
            (blockers if hard else warnings).append(failure)

    geometry = (
        side == "BUY" and stop < entry < target
    ) or (
        side == "SELL" and target < entry < stop
    )
    check("geometry", geometry, "Invalid directional entry/SL/TP geometry")
    check(
        "cost_inputs",
        valid_cost_inputs,
        "Spread, slippage, and ATR must be finite and nonnegative",
    )
    check("reward_risk", rr >= min_rr, f"Gross R:R {rr:.2f} is below {min_rr:.2f}")
    spread_atr = safe_spread / safe_atr if safe_atr > 0 else None
    check(
        "spread",
        valid_cost_inputs and (spread_atr is None or spread_atr <= 0.12),
        "Spread is negative or exceeds 0.12 ATR",
    )
    check(
        "cost_to_risk",
        math.isfinite(cost_r) and cost_r <= max_round_trip_cost_r,
        (
            f"Round-trip cost {cost_r:.3f}R exceeds "
            f"{max_round_trip_cost_r:.3f}R"
        ),
    )
    if data_age_seconds is not None:
        check(
            "feed_freshness",
            0 <= float(data_age_seconds) <= max_data_age_seconds,
            (
                f"Feed age {float(data_age_seconds):.1f}s exceeds "
                f"{max_data_age_seconds:.1f}s"
            ),
        )
    if signal_age_seconds is not None and max_signal_age_seconds is not None:
        check(
            "signal_freshness",
            0 <= float(signal_age_seconds) <= max_signal_age_seconds,
            (
                f"Signal age {float(signal_age_seconds):.1f}s exceeds "
                f"{max_signal_age_seconds:.1f}s"
            ),
        )
    if bar_closed is not None:
        check("closed_bar", bool(bar_closed), "Decision candle is not closed")
    check("session", session.get("quality") != "AVOID", "Rollover/avoid session")
    check(
        "volatility",
        volatility.get("regime") != "EXTREME",
        "Extreme volatility regime",
    )
    check("mtf", mtf.get("label") != "CONFLICTING", "Higher-timeframe conflict")
    if news_decision is not None:
        check(
            "news",
            not bool(getattr(news_decision, "blocked", False)),
            str(getattr(news_decision, "reason", "Blocking news event")),
        )

    groups = int(getattr(vote_result, "agreeing_groups", 0) or 0)
    vote_side = str(getattr(vote_result, "side", "WAIT"))
    if vote_result is not None:
        check("independent_groups", groups >= 2, "Fewer than two independent evidence groups")
        check("vote_alignment", vote_side == side, f"Evidence vote is {vote_side}, not {side}")

    confidence = max(0.0, min(100.0, _finite(getattr(pattern, "confidence", 0.0))))
    vote_margin = max(0.0, _finite(getattr(vote_result, "score", 0.0)))
    mtf_alignment = max(-1.0, min(1.0, _finite(mtf.get("alignment_score", 0.0))))
    evidence_score = (
        0.45 * confidence
        + 20.0 * min(groups, 3) / 3.0
        + 20.0 * vote_margin
        + 15.0 * max(0.0, mtf_alignment)
    )
    evidence_score = round(max(0.0, min(100.0, evidence_score)), 2)

    probability = None
    probability_input = (
        calibrated_probability_lower_bound
        if calibrated_probability_lower_bound is not None
        else calibrated_probability
    )
    if probability_input is not None:
        value = _finite(probability_input)
        if 0.0 <= value <= 1.0:
            probability = value
            if calibrated_probability_lower_bound is not None:
                warnings.append(
                    "Expected value uses the calibration uncertainty lower bound"
                )
        else:
            blockers.append("Calibrated probability must be between 0 and 1")
    elif require_calibration:
        blockers.append("No out-of-sample calibrated probability")
    else:
        warnings.append("Expected value unavailable without calibrated probability")
    if calibration_samples is not None:
        try:
            sample_value = int(calibration_samples)
            valid_samples = (
                not isinstance(calibration_samples, bool)
                and float(calibration_samples) == sample_value
                and sample_value >= 0
            )
        except (TypeError, ValueError, OverflowError):
            sample_value = 0
            valid_samples = False
        if not valid_samples:
            blockers.append("Calibration sample count must be a nonnegative integer")
        elif probability is not None and sample_value < int(min_calibration_samples):
            blockers.append(
                f"Calibration sample {sample_value} is below "
                f"{int(min_calibration_samples)}"
            )

    breakeven = None
    expected_value = None
    if (
        probability is not None
        and net_reward_r > 0
        and math.isfinite(net_loss_r)
    ):
        breakeven = net_loss_r / (net_reward_r + net_loss_r)
        expected_value = (
            probability * net_reward_r
            - (1.0 - probability) * net_loss_r
        )
        check(
            "expected_value",
            expected_value >= min_expected_value_r,
            (
                f"Net EV {expected_value:.3f}R is below "
                f"{min_expected_value_r:.3f}R"
            ),
        )

    status = "BLOCKED" if blockers else (
        "QUALIFIED" if probability is not None else "RESEARCH_ONLY"
    )
    return TradeLogicDecision(
        status=status,
        side=side,
        evidence_score=evidence_score,
        calibrated_probability=(
            round(probability, 6) if probability is not None else None
        ),
        breakeven_probability=(
            round(breakeven, 6) if breakeven is not None else None
        ),
        expected_value_r=(
            round(expected_value, 6) if expected_value is not None else None
        ),
        net_reward_r=round(net_reward_r, 6),
        net_loss_r=round(net_loss_r, 6) if math.isfinite(net_loss_r) else math.inf,
        blockers=tuple(blockers),
        warnings=tuple(warnings),
        checks=tuple(checks),
    )


def _finite(value, fallback=0.0) -> float:
    try:
        number = float(value)
        return number if math.isfinite(number) else float(fallback)
    except (TypeError, ValueError):
        return float(fallback)