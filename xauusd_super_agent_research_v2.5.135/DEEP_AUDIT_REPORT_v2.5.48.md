# Deep audit — v2.5.48

## Scope and confirmed findings

Followed the v2.5.47 stored-peak boundary into final closure, checker data errors and strict audit outbox serialization. All experiments used synthetic temporary SQLite trades; no real broker orders, account trades or production history were modified.

The old close_trade merged existing peaks with SQLite MAX without validating them. Negative values could be silently repaired to zero, text could remain text, and nonfinite values could reach the closure packet. A standalone baseline reproduction acknowledged a LOSS closure whose audit mfe_r was TEXT '1_0'. This is invalid final-excursion evidence, not proof that its independently supplied P&L was fabricated.

Infinity/BLOB values can also prevent explicit ERROR closure because strict outbox JSON cannot serialize them. A standalone baseline reproduction raised ValueError for infinity serialization, left the trade OPEN and created no closure outbox row. The checker therefore could not acknowledge the intended data-error transition. Python-parseable text peaks were rejected at monitoring persistence in v2.5.47, but the checker still accepted them during its snapshot float conversion, leaving a repeated update-error path rather than explicit data-error handling.

## Fix and evidence policy

A shared stored-peak validator requires native int/float, finite and nonnegative values, retaining documented legacy NULL-to-zero compatibility. Monitoring validates before and after its merge; checker snapshot validation uses the same rule. This is a numeric/shape guard, not source provenance authentication.

Inside the existing closure writer transaction, stored peaks are read and validated before update. Normal WIN/LOSS/EXPIRED closes refuse invalid stored excursions, leaving source state unchanged. With an explicit ERROR request, invalid fields are not healed or overwritten by new numeric extrema: their original SQLite values remain in the terminal row for inspection. Valid fields still merge with supplied extrema.

The corresponding audit metrics for invalid fields are null, with excursion_integrity=INVALID_STORED, invalid_excursion_fields and source_excursion_types. No infinity, NaN text or BLOB is copied into a valid-looking numeric audit field; raw contents are not copied into the JSON packet. The ERROR status and required zero P&L remain the existing data-error convention, not a claim of realized broker P&L. Ordinary valid closure payloads retain their shape.

Closure state, watermark and outbox packet still commit together. A failed outbox write rolls the transition back and permits replay after verified rollback. A late commit error can leave the whole ERROR transition persisted and still triggers quarantine; no success acknowledgement is manufactured. Timestamp/price fences are not bypassed merely because status is ERROR.

## Regression evidence

24 new methods cover normal outcome rejection, infinity/negative/text/BLOB source retention, unknown per-field audit metrics, both invalid fields, no repair by supplied extrema, valid/legacy merges, invalid incoming values, outbox rollback/replay, commit before/after persistence, checker confirmation for corrupt peaks/side, stale/conflicting quotes, one-time closure and verified chained audit delivery.

Against v2.5.47: 3 assertion failures, 14 errors and 7 passes across 24 methods; no skips. These are regression outcomes, not 17 independent bug counts. Baseline standalone reproductions confirm audit blockage and nonnumeric normal-closure evidence directly. All 1,417 current source tests passed. No inherited behavioral assertion was relaxed; build-version expectations advanced to 2.5.48. Syntax/clean staging/extracted archive evidence is recorded separately.

## Limits and remaining gates

- Preserved raw ERROR excursion columns remain invalid evidence. Naive whole-row JSON dumps or aggregates across all statuses are not made safe. Consumers must exclude ERROR from normal performance statistics and honor sanitized audit integrity metadata.
- Field/type metadata is not a cryptographic commitment to the original bad value. Privileged later row edits, source deletion, hand-edited schemas/triggers and forensic restoration are not authenticated or repaired by this change.
- Legacy NULL-as-zero remains; SQLite NULL cannot establish whether an older source meant a default, missing evidence or a historically coerced NaN. This pass does not reconstruct unknowable original values.
- Normal closure validates excursions and incoming values, not every dimension of broker fill provenance, opening geometry/timing or independent P&L calculation. Those claims require separate evidence and broker shadow validation.
- ERROR still obeys quote watermarks. Stale/conflicting/absent observations on tracked trades can require a fresh consistent quote or deliberate operator review; no safety-fence bypass is added.
- A late commit error may follow persistence. Existing quarantine requires explicit reopen and coordinated state inspection before retrying. Best-effort native close/rollback is not guaranteed disposal.
- Atomicity remains per transition/trade, not an entire multi-trade tick or cross-file audit/risk unit. Audit delivery is replayable outbox behavior, not a universal exactly-once observer/console guarantee.
- Custom checker rows must provide native numeric/NULL excursions or explicit invalid data; permissive float-coercion adapters are not silently grandfathered. No new public method signatures or dependencies are introduced here.
- Existing trusted local/same-filesystem hard-link backup requirements remain. Hidden stages are not recovery files; structural integrity is not cross-file lineage authentication.
- Native Windows/Python 3.12/Tk/MT5, stale/reconnect/rollover/DST scenarios, sustained scanner/checker/server contention, forced-kill/WAL/coordinated restore and intended broker demo-shadow comparison remain outstanding pre-enhancement gates.

Schemas stay web/paper/tracker 4/3/3 and OHLC manifest 1. No strategy/threshold expansion, dependency, order execution or production certification. No claim that every possible bug is removed. Stop all launchers and preserve complete coordinated runtime state before upgrade. Shared live-MT5 SDK backtesting remains disabled.
