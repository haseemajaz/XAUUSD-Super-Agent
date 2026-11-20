# v2.5.32 — Calibration and persisted evidence integrity

Maintenance only. No new strategy, dependency or order-execution capability.

- Event-backtest admission now uses the selected calibration estimate's actual bin count, not total subgroup/global support. Prior-only and empty-selected-bin forecasts cannot satisfy the default sample gate. Probability requirements cannot be met without a calibrator. Explicit min_calibration_samples=0 remains an operator opt-out.
- Calibrator configuration, fitted bin structure/counts and cached smoothed probabilities are validated at prediction, save and load. Non-finite/duplicate JSON and inconsistent evidence are refused. Percentage confidences must be within 0..100 and the fitted domain; out-of-domain predictions no longer clamp into an unrelated bin.
- Calibration save uses the shared durable atomic JSON helper while preserving CWD-relative paths. Failed replacement leaves the previous model intact.
- Hierarchical group keys use structured JSON arrays instead of ambiguous pipe concatenation. Custom group fields, generator input and all-or-nothing refitting are supported; invalid/duplicate/empty group definitions are refused.
- Drift readers validate all resolved evidence before sample sufficiency or window selection. Null/non-finite PnL, WIN/LOSS sign contradictions, missing/ambiguous close times and invalid chronology quarantine the strategy instead of appearing healthy or merely undersampled.
- Recent/baseline windows sort canonical UTC close instants rather than timestamp text. Explicit aware as_of is supported. Stable scaled means prevent finite extreme inputs overflowing; unrepresentable comparison deltas quarantine rather than emitting Infinity.
- Forward-demo outcomes require unique headers, required columns, exact row widths and strict CSV quoting. Read/decode/parser failures produce data-integrity failure, not silent successful evidence.
- Outcome CSV physical reordering no longer changes the curve/bootstrap inputs. Reports explicitly label AUDIT_SIGNAL_ORDER_NOT_REALIZED_CLOSE_TIME: drawdown is a deterministic decision-order R curve, not realized account-equity drawdown.

## Compatibility and upgrade
Schemas remain web/paper/tracker 4/3/3. Stop every launcher and back up the whole coordinated data/audit/risk/ownership set before replacing code. Preserve existing histories and bindings. Do not delete a ledger to avoid a quarantine.

Existing valid fitted calibration JSON remains compatible; inconsistent/unfitted serialized models are refused. Refit from verified chronological completed evidence rather than editing cached probabilities. Hierarchical model_scope strings now use JSON arrays; GLOBAL is unchanged. sample_count() remains total model support for diagnostics; admission uses estimate.total.

Legacy resolved paper rows need verified aware open/close times and consistent signed PnL. Missing/naive times are not guessed or silently treated as opened_utc. Historical drift evaluation requires an appropriate frozen ledger and aware as_of; resolved evidence beyond that cutoff is invalid for that evaluation.

986 tests pass, including 41 new regression methods. Some historical test fixtures were corrected to include genuine resolved-close timestamps, retaining their original expectancy/window assertions. Native Windows/MT5/Tk startup, broker fills and long operational soak/recovery remain unverified here. Live MT5 backtesting remains disabled because of global SDK ownership.
