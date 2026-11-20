# Deep audit — v2.5.49

## Scope and reproduced defects

Bounded source audit of the final paper-trade closure boundary and its live checker caller. Synthetic temporary SQLite ledgers only; no broker or production account data used.

The new 32-method suite against v2.5.48 produced 20 failures and 12 passes, with no errors/skips. Those failures are regression outcomes, not 20 independent bug counts. Examples: BUY exit 99 at entry 100/stop 99 could claim WIN +1R; a valid 104 exit could claim +40R instead of +4R; malformed opening times and wrong-side stored levels did not prevent normal closes. Python-parseable SQLite TEXT entry '1_00' could be coerced by the checker into normal price evidence.

## Corrections

### Stored executable geometry

A shared validator requires exact stored BUY/SELL direction and native SQLite numeric entry/stop/target, all finite and positive. Directional ordering is stop < entry < target for BUY and target < entry < stop for SELL. NULL, corrupt text/blobs, nonfinite values, nonpositive levels and reversed geometry cannot become normal closure evidence. The checker uses the same validation before computing excursions or outcome R.

### Gross price-mark consistency

At the final owned transaction boundary, normal closures compute:

- BUY: (exit_price - entry) / abs(entry - stop_loss).
- SELL: (entry - exit_price) / abs(entry - stop_loss).

The supplied pnl_r must be finite and match with relative tolerance 1e-10 and zero absolute tolerance. Computed overflow is rejected. WIN requires positive computed R and LOSS negative computed R. EXPIRED remains censored and may have positive, zero or negative gross mark; it is not converted into WIN/LOSS. Valid partial/manual closes remain legal even before a stop/target is reached. No rounding of broker price precision was added.

### Opening and observation time

Normal closures parse stored opening stamps, preserving legacy naive-as-UTC semantics and normalizing aware offsets. Normalization overflow is invalid. Broker observation must not precede opening; processing timestamp is used only when observation is absent. closed_utc remains processing/decision time, not a fabricated broker fill time. Checker uses the same opening parser and retains its existing future/stale quote policy.

### Error and transactional compatibility

ERROR closures retain zero-P&L policy and may close corrupt geometry/opening rows without silently repairing them. Existing v2.5.48 excursion evidence/null metadata remains intact. Closed/stale quote no-ops and conflicting watermark rejection precede new stored validation. Row, quote watermark and outbox remain one transaction. Verified outbox rollback permits replay; late commit exception may already persist a consistent closure but still quarantines the instance and returns no success acknowledgement.

## Validation

32 new regression methods cover contradictions, gross-R inflation/understatement, corrupt geometry, overflow, timestamps, partial BUY/SELL exits, precision tolerance, signed censored marks, ERROR evidence retention, quote fences, rollback/replay and late commit quarantine. Source, clean-stage and extracted-archive full-suite results are recorded in the validation report/release handoff. Python AST/compile and standalone/embedded JavaScript checks are required. Packaging verifies exact members, ZIP CRC and each manifest payload hash.

## Limits and enhancement gates

- Arithmetic validation is not broker fill authentication, trigger/horizon proof or a guarantee of profitable signals.
- Gross pnl_r excludes commissions, swaps and fees. Adapters using net P&L must change basis or use a separately defined field, not bypass validation.
- Privileged database edits and existing historical closures are not automatically repaired or authenticated.
- ERROR rows intentionally may retain invalid raw evidence; consumers must exclude them from normal performance evidence and respect sanitized audit fields.
- No schemas changed (web/paper/tracker 4/3/3; OHLC manifest 1), no execution or strategy expansion, no dependency changes.
- Native Windows/Python 3.12/Tk/MT5 and actual broker quotes/fills remain untested here. Run demo-shadow validation and Windows filesystem/contention tests before enhancements.
- Continue sustained scanner/checker concurrency, forced shutdown/WAL recovery and coordinated backup/restore validation. Existing quarantine, custom-adapter, hard-link backup and shared live-MT5 SDK restrictions remain.
