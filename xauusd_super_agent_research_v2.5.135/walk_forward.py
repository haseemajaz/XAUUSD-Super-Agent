"""Chronological walk-forward selection and confidence calibration."""

from __future__ import annotations

from dataclasses import replace
from event_backtester import EventBacktester, summarize, _validated_config, _required_columns
from calibration import (
    HierarchicalBinnedCalibrator,
    calibration_metrics,
)
import math
import statistics
from decimal import Decimal, localcontext
from research_geometry import real_number
from research_statistics import integer, profit_factor


def chronological_folds(length, train_bars, test_bars, step_bars=None):
    length = integer(length, "length", 0)
    train_bars = integer(train_bars, "train_bars", 1)
    test_bars = integer(test_bars, "test_bars", 1)
    step = test_bars if step_bars is None else integer(step_bars, "step_bars", 1)
    train_start = 0
    while train_start + train_bars + test_bars <= length:
        train_end = train_start + train_bars
        test_end = train_end + test_bars
        yield train_start, train_end, test_end
        train_start += step


def _selection_z(alpha, trials):
    # Symmetry avoids 1-small_tail rounding to 1 before inv_cdf.
    with localcontext() as context:
        context.prec = 3000
        tail = float(Decimal.from_float(alpha) / Decimal(trials))
    if not 0 < tail < 1:
        raise ValueError("Selection tail probability exceeds representable precision")
    z = -statistics.NormalDist().inv_cdf(tail)
    if not math.isfinite(z):
        raise ValueError("Selection quantile exceeds finite precision")
    return z


def _selection_statistics(values, z):
    """Unrounded mean, sample SEM and existing one-sided selection score."""
    if not values:
        return 0.0, None, None
    with localcontext() as context:
        context.prec = 3000 + len(str(len(values)))
        exact = [Decimal.from_float(value) for value in values]
        n = len(exact)
        mean = sum(exact, Decimal(0)) / n
        def measured(value, label):
            result = float(value)
            if not math.isfinite(result) or (result == 0 and value != 0):
                raise ValueError(label + " exceeds finite evidence precision")
            return result
        mean_result = measured(mean, "Selection expectancy")
        if n < 2:
            return mean_result, None, None
        # Form SEM directly: an unrepresentable sample SD can have a finite SEM.
        sem = (sum(((value-mean)**2 for value in exact), Decimal(0)) / (n*(n-1))).sqrt()
        sem_result = measured(sem, "Selection standard error")
        lower = mean - Decimal.from_float(z) * sem
        # Preserve the established unavailable-score fallback for a truly
        # nonrepresentable final lower bound, not an overflowing intermediate.
        lower_result = float(lower)
        if not math.isfinite(lower_result):
            lower_result = None
        elif lower_result == 0 and lower != 0:
            raise ValueError("Selection score exceeds finite evidence precision")
        return mean_result, sem_result, lower_result


def run_walk_forward(
    df,
    signal_fn,
    base_config,
    confidence_candidates=(70.0, 75.0, 80.0),
    train_bars=5000,
    test_bars=1000,
    min_calibrated_probability=0.50,
    selection_validation_fraction=0.30,
    min_selection_trades=20,
    familywise_alpha=0.10,
    declared_trials=None,
):
    """Tune only on each past train window, then evaluate the next window.

    Candidate thresholds are ranked only on the final nested validation
    segment of each training fold.  The lower bound is adjusted for the number
    of declared trials, reducing small-sample and multiple-testing selection
    bias. Test outcomes may use a post-test tail, but test decisions cannot.
    """
    base_config = _validated_config(base_config)
    train_bars = integer(train_bars, "train_bars", 1)
    test_bars = integer(test_bars, "test_bars", 1)
    min_selection_trades = integer(min_selection_trades, "min_selection_trades", 1)
    selection_validation_fraction = real_number(selection_validation_fraction, "selection_validation_fraction")
    familywise_alpha = real_number(familywise_alpha, "familywise_alpha")
    min_calibrated_probability = real_number(min_calibrated_probability, "min_calibrated_probability")
    if not 0 < selection_validation_fraction < 1:
        raise ValueError("selection_validation_fraction must be between 0 and 1")
    if not 0 < familywise_alpha < 1:
        raise ValueError("familywise_alpha must be between 0 and 1")
    if not 0 <= min_calibrated_probability <= 1:
        raise ValueError("min_calibrated_probability must be between 0 and 1")
    if train_bars <= base_config.warmup_bars + 1:
        raise ValueError("train_bars must exceed warmup_bars by at least 2")
    if isinstance(confidence_candidates, (str, bytes)):
        raise ValueError("confidence_candidates must be a sequence of numeric scalars")
    try:
        confidence_candidates = tuple(confidence_candidates)
    except TypeError as exc:
        raise ValueError("confidence_candidates must be a sequence") from exc
    if not confidence_candidates:
        raise ValueError("confidence_candidates cannot be empty")
    candidate_values = tuple(real_number(value, "confidence candidate") for value in confidence_candidates)
    if (not all(0 <= value <= 100 for value in candidate_values)
            or len(set(candidate_values)) != len(candidate_values)):
        raise ValueError("confidence candidates must be unique finite values from 0 to 100")
    confidence_candidates = candidate_values
    trials = len(confidence_candidates) if declared_trials is None else integer(declared_trials, "declared_trials", 1)
    if trials < len(confidence_candidates):
        raise ValueError("declared_trials cannot be below candidate count")
    z_score = _selection_z(familywise_alpha, trials)
    # Capture all execution data once, including folds/tails not yet consumed.
    # Per-run copies alone cannot isolate later folds from caller mutation.
    df = _required_columns(df)
    reports = []
    for fold, (start, train_end, test_end) in enumerate(
        chronological_folds(len(df), train_bars, test_bars), start=1
    ):
        train = df.iloc[start:train_end]
        validation_start = min(len(train)-1, max(
            base_config.warmup_bars,
            int(len(train) * (1.0 - selection_validation_fraction)),
        ))
        validation_signal_start = max(
            base_config.warmup_bars - 1,
            validation_start - 1,
        )

        candidates = []
        for threshold in confidence_candidates:
            cfg = replace(base_config, min_confidence=float(threshold))
            trades = EventBacktester(cfg).run(
                train,
                signal_fn,
                signal_start=validation_signal_start,
                signal_end=len(train) - 2,
            )
            summarize(trades)  # Validate resolved/censored accounting before selection.
            values = [
                float(trade.pnl_r) for trade in trades
                if trade.pnl_r is not None
                and math.isfinite(float(trade.pnl_r))
            ]
            expectancy, standard_error, lower = _selection_statistics(values, z_score)
            selection_score = lower if len(values) >= min_selection_trades else None
            candidates.append({
                "threshold": float(threshold),
                "trades": len(values),
                "expectancy_r": expectancy,
                "profit_factor": profit_factor(values),
                "standard_error_r": standard_error,
                "selection_score": selection_score,
                "validation_signal_start": str(
                    train.index[validation_signal_start]
                ),
            })
        eligible = [x for x in candidates if x["selection_score"] is not None]
        if eligible:
            chosen = max(
                eligible,
                key=lambda x: (
                    x["selection_score"],
                    x["profit_factor"] or 0,
                    x["trades"],
                ),
            )
        else:
            # Explicit fallback for sparse folds: prefer sample size, then
            # expectancy. The report exposes that the floor was not met.
            chosen = max(
                candidates,
                key=lambda x: (x["trades"], x["expectancy_r"]),
            )
        best_threshold = chosen["threshold"]
        train_cfg = replace(
            base_config, min_confidence=float(best_threshold)
        )
        train_trades = EventBacktester(train_cfg).run(
            train, signal_fn
        )

        calibrator = HierarchicalBinnedCalibrator().fit([
            {
                "confidence": t.confidence,
                "won": t.pnl_r > 0,
                "pattern": t.pattern,
                "timeframe": t.timeframe,
            }
            for t in train_trades if t.pnl_r is not None
        ], fitted_through=str(train.index[-1]))

        test_cfg = replace(
            base_config,
            min_confidence=float(best_threshold),
            min_calibrated_probability=min_calibrated_probability,
        )
        # The final training bar can generate a decision whose next-bar fill is
        # the first test observation.  No test-bar close is used for that entry.
        test_start_offset = train_end - start - 1
        # Include enough later bars to resolve the final test entry. These rows
        # are outcome-only because signal_end remains inside the test window.
        outcome_end = min(
            len(df),
            test_end + max(0, base_config.max_hold_bars - 1),
        )
        train_test_and_tail = df.iloc[start:outcome_end]
        test_signal_end = test_end - start - 2
        test_trades = EventBacktester(test_cfg, calibrator).run(
            train_test_and_tail,
            signal_fn,
            signal_start=test_start_offset,
            signal_end=test_signal_end,
        )
        test_probability_rows = [
            {
                "probability": trade.calibrated_probability_point,
                "won": trade.pnl_r > 0,
            }
            for trade in test_trades
            if trade.pnl_r is not None
            and trade.calibrated_probability_point is not None
        ]
        reports.append({
            "fold": fold,
            "train_start": str(train.index[0]),
            "train_end": str(train.index[-1]),
            "test_start": str(df.index[train_end]),
            "test_end": str(df.index[test_end - 1]),
            "selected_min_confidence": best_threshold,
            "selection_method": (
                "nested_validation_multiple_testing_adjusted_lower_bound"
            ),
            "selection_validation_fraction": selection_validation_fraction,
            "selection_validation_start": str(
                train.index[validation_signal_start]
            ),
            "minimum_selection_trades": int(min_selection_trades),
            "declared_trials": trials,
            "familywise_alpha": familywise_alpha,
            "selection_z_score": round(z_score, 6),
            "selection_fallback_used": not bool(eligible),
            "candidate_diagnostics": candidates,
            "train": summarize(train_trades),
            "test": summarize(test_trades),
            "calibration_bins": [
                vars(item) for item in calibrator.bins
            ],
            "calibration_group_samples": calibrator.group_samples,
            "calibration_global_samples": calibrator.global_samples,
            "calibration_group_models": sorted(
                calibrator.group_models
            ),
            "test_calibration": calibration_metrics(
                test_probability_rows
            ),
        })
    return reports