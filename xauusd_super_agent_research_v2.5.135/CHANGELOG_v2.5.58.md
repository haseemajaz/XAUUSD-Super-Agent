# v2.5.58 — Consistent evaluation clocks and atomic deduplication

## Corrected
- Live filter processing captures one aware UTC evaluation instant before bias work and reuses it for killzone and dedup decisions. Explicit historical instants never sample the host clock.
- Session, dedup and portfolio evaluation reject naive, missing/invalid and unsupported sub-microsecond instants rather than guessing UTC or truncating precision. Session context retains aware ISO input and exposes `evaluated_utc`.
- Dedup buckets use exact integer microseconds, including pre-epoch and distant-future boundaries. Cleanup retains buckets until their actual end instead of discarding still-live long windows after two hours.
- Filter emissions use a per-instance locked check-and-register claim. Concurrent calls cannot both claim the same direction/timeframe/bucket slot within that instance.
- Filter construction validates finite 0–100 confidence, known grades and genuine positive integer limits/windows. Dedup enable flags must be booleans; invalid evaluation clocks fail before bias or dedup effects.
- Portfolio evaluation normalizes its clock before querying; unsupported nanosecond precision cannot move weekly boundaries past exact midnight.
- Radar without an explicit evaluation instant uses nominal candle completion, not candle opening. Explicit context is validated even with no frames and reused across frames.

## Compatibility and scope
No session windows, score weights, strategy variants, execution capability, database schemas or history repair were added. Legacy fixed-UTC research windows, DST-aware live windows and fixed-UTC portfolio labels remain distinct policies. The existing radar sample fixture now declares UTC explicitly; no existing assertions were removed or relaxed.

The dedup claim is instance-local and in-process, not persistent or cross-process, not a portfolio reservation and not a whole-batch transaction. Separate external `is_duplicate`/`register` sequences are still non-atomic. Research callers can disable dedup explicitly. Numeric text remains supported by the shared finite-number converter; configuration attributes are not frozen.

## Verification
1,862 source tests passed, including 51 focused regression methods; all 1,811 existing methods were retained. Against unchanged v2.5.57 implementations, the focused suite produced 38 failures, 3 errors and 10 passes. These are test outcomes, not 41 independent bugs. Release QA and native limitations are documented in the validation and audit reports.
