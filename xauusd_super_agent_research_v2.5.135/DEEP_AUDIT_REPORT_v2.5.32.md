# Deep maintenance audit — v2.5.32

## Scope and verified baseline
This audit follows the research evidence path through calibration persistence, event-backtest admission,
resolved paper drift and forward-demo outcome ingestion. It uses synthetic records and real production
reader/backtester/SQLite/CSV functions, not broker performance data. No strategy optimization was performed.

The exact delivered v2.5.31 archive was restored and verified before work: SHA-256
`05d61c35587ed8915e8aeab6d2588e625fec33356e424da448592dacf60bdcbb`.
ZIP CRC, exact member set/path safety and all 281 payload hashes passed. The unchanged baseline ran
945 tests successfully in 14.772 seconds. Earlier Windows errors are not claimed revalidated natively.

## Reproduced issues on the original build
1. BinnedCalibrator.fit([]) returned a prior-only probability and EventBacktester._select admitted a
   candidate despite the default minimum of 20 empirical outcomes. The minimum-sample gate only ran
   for models implementing sample_count(), which BinnedCalibrator did not implement.
2. Hierarchical support across confidence bins could satisfy that same gate. A subgroup with 30
   completed rows at confidence 60 admitted a candidate at confidence 80 whose selected bin had zero
   empirical observations. Group/global counts are not interchangeable with selected-bin evidence.
3. Editing a saved bin probability to .99 while leaving wins=0,total=0 was accepted on load and
   predict returned .99. Fitted bin count, edge identity, counts and cached smoothed probability lacked
   integrity checks. Duplicate JSON keys could choose the last value, and non-finite JSON was accepted.
4. Pipe group keys collided: pattern A|B/timeframe C and pattern A/timeframe B|C had the same key.
   Non-sequence group_fields and custom pattern fields also had ambiguous behavior. Generator fitting
   could mutate the global model and then fail at len(rows).
5. NaN edges escaped monotonic checks; boolean configuration/confidences became numbers. Training
   accepted 100.5 under the default sentinel edge 101, and prediction outside the fitted percentage
   domain clamped to an unrelated edge bin. Huge finite z could overflow its squared interval term.
6. Saving calibration with direct write_text exposed partial-write risk instead of using the shared
   atomic helper. There was no pre-save consistency validation.
7. A persisted LOSS with +1R was reported Healthy, expectancy=1R and WR=100%. Sparse WIN/Infinity was
   reported Need 19 more outcomes, not quarantined; resolved NULL PnL was excluded altogether.
8. Drift window ordering compared timestamp text rather than instants. 04:00+02:00 sorted ahead of
   03:00Z even though it is earlier. Missing close timestamps fell back to opening times. Baseline
   arithmetic could propagate invalid or overflowing values.
9. Reordering the same forward-demo outcomes changed drawdown from 3R to 4R. CSV with duplicate
   pnl_r headers and cells -1,5 silently used +5R without a data-integrity error. Malformed quote,
   row-width, decode and read failures lacked a coherent integrity-failure contract.

## Implemented corrections and boundaries
### Calibration model integrity
Finite strictly increasing edges and consistent priors are required; native booleans are refused.
Training and prediction confidences must be finite percentages in 0..100 and the actual fitted domain.
The default upper edge 101 still lets confidence 100 belong to the final bin; 100.5 is not a percentage.

Prediction/save/load require exactly one bin per configured interval, matching edges, genuine nonnegative
integer counts with wins<=total, and a finite cached probability consistent with the existing six-decimal
beta-binomial smoothing convention. Public-field mutation is checked at prediction/save. Unfitted models
cannot be saved as usable fitted evidence. A fit with empty rows remains representable as prior bins,
but cannot pass a positive empirical-sample admission gate. Duplicate/non-finite JSON is refused.

Save calls atomic_write_json on the resolved requested path: this deliberately preserves the previous
CWD-relative save/load contract rather than changing it to installed-project-relative. Parent creation,
tempfile/fsync/rename/retry/cleanup use the existing helper. Failure injection verifies old bytes survive.
This is consistency validation, not authentication: an attacker can still forge coherent counts and
probabilities. Obtain calibration evidence only from trusted frozen research artifacts.

Hierarchical keys are JSON arrays, so field values containing separators cannot merge populations.
Field definitions are unique nonempty strings; custom fields are read from the pattern. Iterable rows
are materialized once, and all new models are constructed before replacing the previous fitted state.
model_scope returns the structured key for supported subgroups and GLOBAL for fallback. The existing
sample_count diagnostic continues reporting total model support; selected-bin estimate.total is admission
support. Callers that parse old pipe-delimited scope labels must update.

### Actual event-backtest admission
The real _select path prefers the estimate's empirical total, validates genuine nonnegative integer
support and finite [0,1] probabilities, and applies the configured minimum even if a model does not
implement sample_count(). A custom probability-only model without counts has zero known support and
cannot satisfy a positive minimum. Numeric-text custom probability is normalized after validation.
A requested positive probability threshold with no calibrator now refuses candidates.

Explicit min_calibration_samples=0 remains an intentional research opt-out. adequate_sample is not blindly
used because its estimator default may differ from the actual configured gate; the gate compares the
actual selected count. Returned EventTrade calibration_sample_count records that count. One regression
runs the full chronological EventBacktester.run path and verifies prior-only forecasts emit no trades.

These corrections do not make training leakage-proof automatically. fitted_through remains caller-owned
metadata. Research must freeze training vintages, fit only earlier completed outcomes, and maintain an
out-of-sample/walk-forward evaluation boundary. This release does not attest empirical profitability.

### Drift evidence and windows
The reader takes a locked snapshot of all WIN/LOSS rows for the requested pattern, including NULL PnL,
and validates them before sparse-sample or recent/baseline decisions. Values must be finite; WIN is >0R,
LOSS is <0R; both timestamps must be aware and microsecond-or-coarser, with opened<=closed<=evaluation.
Malformed evidence produces quarantine with no fabricated metrics. EXPIRED/ERROR/OPEN rows remain excluded.
The actual resolved row count is retained even when evidence is invalid.

Windows are selected from parsed UTC close instants, with ID tie-breaking. An optional aware as_of gives
historical callers an explicit evaluation contract; default live evaluation is aware UTC now. A historical
caller must use a suitable frozen ledger: outcomes beyond the supplied cutoff are rejected, not relabeled
as past evidence. Legacy missing/naive close times require verified reconciliation, not host-time guessing.

Means normalize by maximum absolute magnitude before fsum and rescale afterward. Merely dividing each
value by n still overflowed for three maximum-finite floats; that additional boundary is now tested.
Recent/baseline means stay finite for repeated extreme finite values. An unrepresentable change between
the two means quarantines instead of persisting Infinity. Quarantine for poor expectancy/win rate remains
the same policy; clean sparse samples still return the existing need-more-evidence decision.

The integrity-first reader now inspects all resolved rows rather than only a SQL-limited text-sorted
window. This deliberately exposes corruption outside the current window but adds O(history) reading and
O(history log history) sorting; benchmark very large ledgers before a long live soak. No index/schema
migration or automatic history correction is performed.

### Forward-demo CSV and ordering
Outcomes require event_hash/pnl_r, unique nonempty column names and exact row width. Strict CSV quoting
is enabled. Read/decode/parser failures become data_errors and keep acceptance NOT_READY. Additional
named columns remain supported. Existing unknown/duplicate/blocked hash and non-finite value checks remain.

Validated outcomes are sorted by verified audit signal sequence before the drawdown/bootstrap curve.
CSV physical reordering therefore cannot change that curve or its acceptance result. The report adds
outcome_ordering=AUDIT_SIGNAL_ORDER_NOT_REALIZED_CLOSE_TIME and explicitly explains that limitation in
research_boundary. Signals may overlap and close in another order. This is a deterministic decision-order
R curve, NOT broker cash equity or realized close-time maximum drawdown. Do not use the gate as proof of
actual account drawdown without close-time/fill reconciliation.

## Validation
41 new regression methods cover the reproduced model/domain/group/atomic-save/admission defects, UTC
windowing/sign/sparse/null/baseline corruption, finite extreme arithmetic, explicit evaluation time,
strict outcome schema/parse/IO contracts and deterministic reordered reports. Production functions and
real SQLite/CSV/tempfiles are exercised. Synthetic error injection does not constitute native disk/MT5
or Windows AV/locking validation. Existing scanner/server/process/ownership/lifecycle/ledger suites remain.

Historical drift fixtures were purpose-preservingly corrected to provide aware real close timestamps;
original sample/expectancy/window assertions remain. One existing scope assertion now checks the new JSON
array representation. Version assertions advance to 2.5.32. Database schemas remain web/paper/tracker 4/3/3.
No coordinated history, ownership binding, risk anchor or audit chain is reset. No automatic execution,
new strategy or dependency was added. Exact validation/package counts are in VALIDATION_REPORT_v2.5.32.txt.

## Required work before enhancements
- Broker-specific Windows/Python/Tk/MT5 startup, reconnect, stale feed, rollover/DST, spread spike,
  shutdown and demo-fill comparison; live SDK-based backtesting remains intentionally disabled.
- Concurrent scanner/checker/server soak and forced-kill SQLite WAL/backup/ownership recovery.
- Frozen training/calibration data with out-of-sample performance and decision/close-time lineage.
  This consistency pass does not authenticate counts or automatically enforce fitted_through chronology.
- Forward-demo outcomes need verified actual close times, costs and broker fills for cash-equity risk
  claims. Current deterministic audit-order curve is not that evidence.
- Benchmark full-history drift reads at intended history size; explicitly reconcile corrupt legacy rows.
- Remaining helper-level statistical rounding and extreme aggregate arithmetic outside the new drift
  reader warrant a dedicated numerical reporting audit. No claim is made that every reporting input,
  malformed audit payload shape or all possible bugs are covered by this release.
- Calendar source completeness/authentication and macro publication-vintage limitations from v2.5.31
  remain. Use required news coverage/fail-closed policy explicitly where appropriate.
