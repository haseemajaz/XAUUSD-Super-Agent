"""Generate a deterministic, preregistered forward-demo evidence report."""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

from app_paths import atomic_write_json
from audit_log import AuditLogger
from build_info import provenance
from research_statistics import finite_number, finite_values, finite_mean, finite_sum, drawdown, profit_factor, integer


def load_jsonl(path):
    if not Path(path).exists():
        return [], [f"Audit file not found: {path}"]
    try:
        return AuditLogger.read_verified(path), []
    except (ValueError, OSError) as exc:
        return [], [str(exc)]


def _event_approved(event):
    if not _signal_metadata_valid(event):
        return False
    plan = event.get("trade_plan")
    if not isinstance(plan, dict) or plan.get("approved") is not True:
        return False
    context = event.get("filter_context", {})
    if not isinstance(context, dict):
        return False
    for key, field in (("portfolio_risk", "allowed"), ("paper_admission", "admitted")):
        if key in context:
            decision = context[key]
            if not isinstance(decision, dict) or decision.get(field) is not True:
                return False
    if "news_gate" in context:
        news = context["news_gate"]
        if not isinstance(news, dict) or news.get("blocked") is not False:
            return False
    return True


def wilson_interval(wins, total, z=1.959963984540054):
    wins = integer(wins, "wins")
    total = integer(total, "total")
    if wins > total:
        raise ValueError("wins and total are inconsistent")
    z = finite_number(z, "z")
    if z <= 0 or not math.isfinite(z * z):
        raise ValueError("z must be positive with a finite square")
    if total == 0:
        return [None, None]
    try:
        n = float(total)
    except OverflowError as exc:
        raise ValueError("total exceeds finite statistical range") from exc
    if not math.isfinite(n):
        raise ValueError("total exceeds finite statistical range")
    rate = wins / total
    z2_n = z * z / n
    denominator = 1 + z2_n
    centre = (rate + z2_n / 2) / denominator
    margin = (z / math.sqrt(n)) * math.sqrt(rate * (1 - rate) + z2_n / 4) / denominator
    return [round(max(0, centre - margin) * 100, 2),
            round(min(1, centre + margin) * 100, 2)]


def bootstrap_mean_interval(values, *, seed=2300, samples=5000, digits=4):
    samples = integer(samples, "samples", 2)
    seed = integer(seed, "seed", None)
    values = finite_values(values)
    if not values:
        return [None, None]
    rng = random.Random(seed)
    count = len(values)
    means = sorted(finite_mean([rng.choice(values) for _ in range(count)])
                   for _ in range(samples))
    result = [means[int(samples * 0.025)], means[min(samples - 1, int(samples * 0.975))]]
    return result if digits is None else [round(value, digits) for value in result]


def max_drawdown_r(values, *, digits=4):
    result = drawdown(values)
    return result if digits is None else round(result, digits)


def grouped(values):
    return {key: {"trades": len(group), "total_r": round(finite_sum(group), 4),
                  "expectancy_r": round(finite_mean(group), 4),
                  "expectancy_ci95_bootstrap": bootstrap_mean_interval(group)}
            for key, group in sorted(values.items())}


def positive_concentration(groups, *, digits=4):
    positive = [max(0.0, finite_sum(values)) for values in groups.values()]
    scale = max(positive, default=0.0)
    result = 1 / math.fsum(value / scale for value in positive) if scale else None
    return result if result is None or digits is None else round(result, digits)


def _rule_version_valid(event):
    rule = event.get("rule_version")
    if not isinstance(rule, str) or not rule.strip() or rule.strip().upper() == "UNKNOWN":
        return False
    return True


def _signal_metadata_valid(event):
    if not _rule_version_valid(event):
        return False
    return all(event.get(key) is None or isinstance(event[key], str) and bool(event[key].strip())
               for key in ("grade", "side"))


def _label(event, key):
    value = event.get(key)
    return value if isinstance(value, str) and value.strip() else "UNKNOWN"


def build_report(
    audit_path,
    outcomes_path,
    *,
    min_outcomes=100,
    max_drawdown=10.0,
    max_regime_concentration=0.80,
    bootstrap_seed=2300,
):
    min_outcomes = integer(min_outcomes, "min_outcomes", 1)
    bootstrap_seed = integer(bootstrap_seed, "bootstrap_seed", None)
    max_drawdown = finite_number(max_drawdown, "max_drawdown")
    max_regime_concentration = finite_number(max_regime_concentration, "max_regime_concentration")
    if max_drawdown < 0:
        raise ValueError("max_drawdown must be nonnegative")
    if not 0 <= max_regime_concentration <= 1:
        raise ValueError("max_regime_concentration must be between 0 and 1")
    all_events, errors = load_jsonl(audit_path)
    events = [
        row for row in all_events if row.get("event_type") == "signal_decision"
    ]
    event_by_hash = {}
    for event_number, row in enumerate(events, start=1):
        if not _signal_metadata_valid(row):
            errors.append(f"Signal event {event_number}: invalid rule/grade/side metadata")
        event_hash = row.get("event_hash")
        if not event_hash:
            errors.append(f"Signal event {event_number}: missing event_hash")
        elif event_hash in event_by_hash:
            errors.append(f"Signal event {event_number}: duplicate event_hash")
        else:
            event_by_hash[event_hash] = row
    outcome_rows = []
    seen = set()
    if not Path(outcomes_path).exists():
        errors.append(f"Outcome file not found: {outcomes_path}")
    else:
        try:
            with Path(outcomes_path).open(newline="", encoding="utf-8-sig") as handle:
                reader = csv.DictReader(handle, strict=True)
                fields = reader.fieldnames or []
                if (len(fields) != len(set(fields)) or any(not x.strip() for x in fields)
                        or not {"event_hash", "pnl_r"}.issubset(fields)):
                    raise ValueError("Invalid or duplicate outcome CSV headers")
                rows = list(reader)
            for line_number, row in enumerate(rows, start=2):
                if None in row or any(value is None for value in row.values()):
                    errors.append(f"Outcome row {line_number}: malformed column count")
                    continue
                event_hash = (row.get("event_hash") or "").strip()
                if not event_hash:
                    errors.append(f"Outcome row {line_number}: missing event_hash")
                    continue
                if event_hash in seen:
                    errors.append(f"Outcome row {line_number}: duplicate event_hash")
                    continue
                seen.add(event_hash)
                if event_hash not in event_by_hash:
                    errors.append(f"Outcome row {line_number}: unknown event_hash")
                    continue
                event = event_by_hash[event_hash]
                if not _event_approved(event):
                    errors.append(
                        f"Outcome row {line_number}: blocked signal has outcome"
                    )
                    continue
                try:
                    value = float(row.get("pnl_r", ""))
                    if not math.isfinite(value):
                        raise ValueError
                except (TypeError, ValueError):
                    errors.append(f"Outcome row {line_number}: invalid pnl_r")
                    continue
                outcome_rows.append((event, row, value))

        except (OSError, UnicodeError, csv.Error, ValueError) as exc:
            errors.append(f"Outcome CSV unavailable or invalid: {exc}")
    # Deterministic decision-order curve, NOT a realized close-time equity curve.
    audit_order = {event_hash: index for index, event_hash in enumerate(event_by_hash)}
    outcome_rows.sort(key=lambda item: audit_order[item[0]["event_hash"]])
    pnl = [value for _, _, value in outcome_rows]
    wins = sum(value > 0 for value in pnl)
    losses = sum(value < 0 for value in pnl)
    breakeven = sum(value == 0 for value in pnl)
    by_regime = defaultdict(list)
    by_side = defaultdict(list)
    by_session = defaultdict(list)

    def context_name(context, key):
        value = context.get(key) if isinstance(context, dict) else None
        if isinstance(value, dict):
            return str(value.get("name") or "UNKNOWN")
        return str(value or "UNKNOWN")

    for event, _, value in outcome_rows:
        context = event.get("filter_context") or {}
        by_side[str(event.get("side") or "UNKNOWN")].append(value)
        by_regime[context_name(context, "regime")].append(value)
        by_session[context_name(context, "session")].append(value)

    numerical_valid = True
    group_reports = {"by_side": {}, "by_regime": {}, "by_session": {}}
    try:
        expectancy = finite_mean(pnl) if pnl else None
        expectancy_ci = bootstrap_mean_interval(pnl, seed=bootstrap_seed, digits=None)
        drawdown_value = max_drawdown_r(pnl, digits=None)
        regime_concentration = positive_concentration(by_regime, digits=None)
        total_r = finite_sum(pnl)
        factor = profit_factor(pnl)
        group_reports = {"by_side": grouped(by_side), "by_regime": grouped(by_regime),
                         "by_session": grouped(by_session)}
    except ValueError as exc:
        numerical_valid = False
        errors.append(f"Unrepresentable research statistics: {exc}")
        expectancy, expectancy_ci, drawdown_value, regime_concentration = None, [None, None], None, None
        total_r = factor = None
    rule_versions = sorted({
        str(event.get("rule_version") or "UNKNOWN") for event in events
    })
    approved_events = [
        event for event in events
        if _event_approved(event)
    ]
    gates = {
        "minimum_completed_outcomes": {
            "pass": len(pnl) >= min_outcomes,
            "actual": len(pnl),
            "threshold": min_outcomes,
        },
        "positive_expectancy": {
            "pass": expectancy is not None and expectancy > 0,
            "actual": expectancy,
            "threshold": "> 0R",
        },
        "expectancy_ci_lower_positive": {
            "pass": expectancy_ci[0] is not None and expectancy_ci[0] > 0,
            "actual": expectancy_ci[0],
            "threshold": "> 0R",
        },
        "maximum_drawdown": {
            "pass": bool(pnl) and drawdown_value is not None and drawdown_value <= max_drawdown,
            "actual": drawdown_value,
            "limit": max_drawdown,
            "threshold": f"<= {max_drawdown}R",
        },
        "regime_concentration": {
            "pass": (
                regime_concentration is not None
                and regime_concentration <= max_regime_concentration
            ),
            "actual": regime_concentration,
            "limit": max_regime_concentration,
            "threshold": f"<= {max_regime_concentration:.0%}",
        },
        "single_frozen_rule_version": {
            "pass": len(rule_versions) == 1 and all(_rule_version_valid(event) for event in events),
            "actual": rule_versions,
            "threshold": "exactly 1",
        },
        "data_integrity": {
            "pass": not errors,
            "actual": len(errors),
            "threshold": 0,
        },
    }
    configuration = {
        "minimum_completed_outcomes": min_outcomes,
        "maximum_drawdown_r": max_drawdown,
        "maximum_regime_profit_concentration": max_regime_concentration,
        "bootstrap_seed": bootstrap_seed,
        "bootstrap_samples": 5000,
        "outcomes_are_expected_net_of_observed_costs": True,
    }
    return {
        "provenance": provenance(configuration),
        "acceptance_uses_unrounded_metrics": True,
        "numerical_statistics_valid": numerical_valid,
        "outcome_ordering": "AUDIT_SIGNAL_ORDER_NOT_REALIZED_CLOSE_TIME",
        "research_boundary": (
            "Forward-demo evidence only; PASS is not authorization for live "
            "or automatic order execution. Drawdown uses audit signal decision order, "
            "not realized trade-close time or account equity."
        ),
        "signals": len(events),
        "approved": len(approved_events),
        "blocked": sum(
            not _event_approved(e) for e in events
        ),
        "completed_outcomes": len(pnl),
        "completion_rate_pct": (
            round(len(pnl) / len(approved_events) * 100, 2)
            if approved_events else None
        ),
        "rule_versions": rule_versions,
        "grade_counts": dict(Counter(_label(e, "grade") for e in events)),
        "side_counts": dict(Counter(_label(e, "side") for e in events)),
        "overall": {
            "wins": wins,
            "losses": losses,
            "breakeven": breakeven,
            "total_r": round(total_r, 4) if total_r is not None else None,
            "expectancy_r": round(expectancy, 4) if expectancy is not None else None,
            "expectancy_ci95_bootstrap": [round(x, 4) if x is not None else None for x in expectancy_ci],
            "win_rate_pct": round(wins / len(pnl) * 100, 2) if pnl else None,
            "win_rate_ci95_wilson": wilson_interval(wins, len(pnl)),
            "profit_factor": round(factor, 4) if factor is not None else None,
            "max_drawdown_r": round(drawdown_value, 4) if drawdown_value is not None else None,
        },
        **group_reports,
        "regime_positive_r_concentration": round(regime_concentration, 4) if regime_concentration is not None else None,

        "data_errors": errors,
        "acceptance_gates": gates,
        "acceptance_status": (
            "PASS"
            if gates and all(gate["pass"] for gate in gates.values())
            else "NOT_READY"
        ),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--audit", default="data/audit_events.jsonl")
    parser.add_argument("--outcomes", default="data/demo_outcomes.csv")
    parser.add_argument("--output", default="data/demo_report.json")
    parser.add_argument("--min-outcomes", type=int, default=100)
    parser.add_argument("--max-drawdown-r", type=float, default=10.0)
    parser.add_argument("--max-regime-concentration", type=float, default=0.80)
    parser.add_argument("--bootstrap-seed", type=int, default=2300)
    args = parser.parse_args()
    try:
        report = build_report(
            args.audit,
            args.outcomes,
            min_outcomes=args.min_outcomes,
            max_drawdown=args.max_drawdown_r,
            max_regime_concentration=args.max_regime_concentration,
            bootstrap_seed=args.bootstrap_seed,
        )
    except ValueError as exc:
        parser.error(str(exc))
    try:
        atomic_write_json(args.output, report)
    except OSError as exc:
        # v2.5.169 (audit L2): --output to an unwritable path — under
        # an existing file (FileExistsError from mkdir) or pointing
        # at an existing directory (IsADirectoryError from the atomic
        # write) — was a raw traceback. Same class as v2.5.166 L3
        # (digest_cli --output) and v2.5.168 L1 (tick_replay_cli
        # --output): a clean one-line refusal naming the output path
        # instead, exit 1, nothing written. Missing or garbage
        # inputs are not affected — they still exit 0 with an honest
        # zero-signal NOT_READY report.
        print(f"demo_report: cannot write {args.output}: {exc}",
              file=sys.stderr)
        raise SystemExit(1)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()