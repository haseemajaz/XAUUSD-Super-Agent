# v2.5.33 — Numerical reporting and acceptance boundaries

Maintenance-only release. No strategy, order-execution capability, dependency or DB schema change.

- Forward-demo acceptance uses unrounded numerical metrics. A drawdown of 1.00004R no longer passes a 1R limit after display rounding; tiny positive expectancy/CI values do not become zero for the gate. Concentration limits likewise use raw values. Rounded display fields remain, while gate actual/limit fields carry the decision values.
- New shared research_statistics.py normalizes finite inputs, rejects Python/NumPy booleans, uses compensated sums with Decimal overflow fallback, and handles drawdown/profit-factor intermediates without silently overflowing into Infinity. It is used by demo reports, event summaries and drift means.
- Bootstrap means normalize numeric-text operands and remain finite for representable extreme means; invalid counts/seeds are checked even for empty inputs. Wilson intervals require genuine integer counts and valid finite z/squared-z, with safer large-count arithmetic.
- Unrepresentable demo statistics yield NOT_READY, data_errors, numerical_statistics_valid=false and null affected metrics rather than Infinity/NaN or misleading acceptance. Validated record counts remain visible.
- Event summaries reject non-finite resolved outcomes instead of silently dropping them. Only known censored reasons may carry missing PnL, and censored trades cannot carry resolved PnL. Genuine censoring remains excluded from the performance denominator.
- Missing/blank/UNKNOWN rule versions cannot satisfy the frozen-rule gate. Hash-valid malformed grade/side fields fail data integrity rather than crashing histogram aggregation. Optional omitted grade/side fields remain supported for legacy fixtures.
- Report limits are normalized before comparison; boolean or invalid settings are rejected before file reads. The CLI no longer silently clamps invalid settings into apparently valid ones; it exits with an argument error before writing output.

## Compatibility and upgrade
DB schema versions remain web/paper/tracker 4/3/3. Stop all launchers and back up the complete coordinated history/audit/risk/ownership set. Preserve it during upgrade; do not delete evidence to bypass integrity failures.

Report JSON adds acceptance_uses_unrounded_metrics and numerical_statistics_valid; drawdown/concentration gates add numeric limit fields. Rounded overall display metrics can legitimately show 0.0000 while a gate's raw positive value is nonzero. Consumers must use acceptance_status/gates, not recompute acceptance from display fields.

min_outcomes, Wilson/bootstrap counts and bootstrap seed must be genuine integer values (not booleans or integer-valued floats). Supported numeric-text limits/outcomes are normalized to floats. Helper digits=None exposes unrounded values; default display precision is retained. Invalid event summaries now raise ValueError; fix/reconcile evidence rather than treating the error as a successful empty report.

1030/1030 tests pass including 44 new regressions; 131 Python files and 2 standalone + 5 inline JavaScript bundles pass syntax checks. Native Windows/MT5/Tk validation remains outstanding. The audit-signal-order R curve is still not realized account-equity drawdown. Bootstrap independence assumptions, calibrated-data provenance and broker shadow/soak/recovery remain enhancement gates.
