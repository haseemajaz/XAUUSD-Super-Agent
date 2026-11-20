# Deep audit — v2.5.52

## Scope and reproduction

Bounded source audit of reporting/risk multi-query timing, exact stored timestamp precision and lifecycle contradictions. Synthetic temporary SQLite WAL databases and deterministic second-connection writers only; no production/broker history was used.

Against v2.5.51, the final 34-method suite produced 21 failures, 1 error and 12 passes, without skips. These are regression outcomes, not independent bug counts. The error reproduces a report started on valid evidence that then read newly corrupted evidence in a later query; it is not a fixture constraint failure. Early fixture setup constraints were corrected before the final baseline run.

Examples:

- Portfolio first validates a LOSS, then a second connection changes it to WIN; later weekly queries could approve a view inconsistent with the validated loss cap.
- OPEN exposure or additional trades could change between validation, sums and session counting.
- Summary could report OPEN status counts alongside a newly closed WIN total, or old trade status alongside newly inserted candle/logic counts.
- A later LOSS at .900001 seconds could sort behind an older WIN at .100001 seconds when SQLite datetime truncated both to the same second and ID was used as tie-breaker.
- Raw seven-digit fractional opening/closure strings could be silently truncated by fromisoformat; a profitable checker close could mask invalid precision.
- OPEN rows could carry final P&L or closure time while still passing risk as an ordinary open position.

## Corrections

### Coherent SQLite statement snapshots

Portfolio fetches all required trade fields once. Native validation, cached UTC timestamps, exposure, weekly marks, recent loss ordering and session counts use only that materialized set. It does not request a fresh query halfway through evaluation.

Summary uses one SELECT with a left-join anchor and scalar candle/logic counts. Empty trade ledgers still yield the count row. Status counts, completed outcomes and finite statistics derive from the returned rows; counts cannot be mixed with later writer changes.

The deterministic ReadHook tests materialize the first native SQLite read, let a second connection commit, then resume the reader. The fixed paths consistently report the captured state; the next evaluation sees the later state. These are real temporary WAL commits at a controlled interleaving, not a certification of sustained OS scheduling/contention.

Readers remain read-only and introduce no BEGIN/COMMIT/ROLLBACK. An existing caller/admission transaction retains ownership and sees its own uncommitted data. Managed final admission still holds its existing writer reservation; the advisory read snapshot is not a replacement for that reservation.

### Exact time ordering and parsing

Risk caches explicit UTC opening/closing datetimes and derives weekly/session membership and cooldown from them. Recent WIN/LOSS rows sort by exact closed datetime and descending ID only for equal instants. Existing calendar week, session boundaries, future/order validation, thresholds and cooldown durations are unchanged.

A shared parser inspects all fractional runs before fromisoformat truncation. More than six digits is unsupported even if extra digits are zero. The strict stored_stamp identity API still requires an aware timestamp. The separate legacy_stored_stamp API explicitly permits naive-as-UTC paper/risk history; it does not infer machine-local timezone. _stored_opening delegates to it, giving close/monitor/checker paths the same precision safeguards. UTC normalization errors remain invalid evidence.

Risk now uses these parsed UTC values instead of requiring both Python parsing and SQLite datetime parsing. Valid ISO forms supported by the common parser use one interpretation. This does not silently convert unsupported high precision into lower-resolution evidence.

### Contradictory/invalid evidence

OPEN final P&L or closed_utc is invalid lifecycle evidence and blocks portfolio approval. No raw history is automatically healed. Invalid snapshot financial metrics are null and temporal diagnostics are zero placeholders, not partial-prefix counts or proof of empty activity. Consumers must respect the blocked reason and not interpret these counters as healthy evidence.

Submicrosecond stored opening evidence cannot create a normal close or monitor record. The checker records ERROR only after confirmed persistence and retains existing ERROR evidence rules/quote fences. Summary continues its existing native/sign/finite outcome contract; this release does not add trade geometry or time authentication to summary totals.

## Validation

34 new methods cover coherent risk metrics/caps/exposure/cohorts, new/corrupt/repaired writer states, cross-table/empty summaries, single-query counts, caller-owned transactions and rollback ownership, exact microsecond/offset ordering, true ID ties, weekly/session UTC boundaries, legacy naive and strict-aware time policies, precision errors and lifecycle contradictions. All inherited behavioral assertions remain; only current-version expectations advance. Source, clean-stage and extracted-archive full-suite checks, Python/JavaScript validation and exact ZIP payload verification accompany the release.

## Limits and remaining gates

- A coherent read can be stale immediately after it returns. It is not an order/portfolio reservation, a latest-state promise, or a cross-file snapshot. Final managed admission retains its separate writer transaction and rechecks.
- Materialized trade history uses memory proportional to history size; million-row/long contention behavior was not certified. Validation still intentionally checks the full relevant ledger history, not just a recent cohort.
- Numeric/time/lifecycle checks do not authenticate fills, geometry, horizon triggers or privileged coherent edits. Larger supplied excursion history remains caller evidence.
- Schema versions remain web/paper/tracker 4/3/3 and OHLC manifest 1. No strategy, threshold, dependency or order execution was added. No historical timestamps or rows were rewritten.
- Existing custom-adapter, hard-link backup, uncertain-commit quarantine and shared live-MT5 SDK restrictions remain.
- Native Windows/Python 3.12/Tk/MT5, long scanner/checker contention, forced shutdown/WAL/coordinated restore and intended-broker demo-shadow validation remain pre-enhancement gates. Synthetic passes are not live-fill or profitability certification.
