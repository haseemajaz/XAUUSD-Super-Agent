# Deep audit — v2.5.51

## Scope and evidence

Audited persisted paper-performance summary, drift-reader, portfolio risk aggregation and forward-demo report ingestion. Synthetic temporary SQLite data only; no production/broker account history was accessed or modified. Changes are limited to native database evidence and finite arithmetic; forward-demo CSV ingestion was reviewed but not modified.

The new 36-method suite against v2.5.50 produced 27 failures and 9 passes, with no errors/skips. These outcomes are not independent bug counts. Reproductions included:

- Stored TEXT '1_0' is Python-parseable as 10 but SQLite does not aggregate it as 10. It could appear as a zero-valued completed summary and as apparently valid drift evidence.
- Stored OPEN risk TEXT '0_5' could validate as 5 in Python while SQL open-risk SUM interpreted it as zero, concealing exposure.
- Resolved NULL P&L was omitted from summary count rather than reported invalid; contradictory status/sign and opposing infinities could create misleading summary evidence.
- WIN +1e16, LOSS -1, LOSS -1e16 with risk_pct .5 have a -0.5 percentage-point weekly residual. SQL SUM could return zero, bypassing a .25% weekly loss cap. The new test requires both the preserved loss and denial.
- Intermediate floating overflow could reject a mathematically finite cancellation total; truly unrepresentable totals still must fail closed.

## Corrections

### Native stored numeric contract

Shared stored_number accepts only native int/float values returned from SQLite and rejects nonfinite values. It is separate from generic input parsing: CSV strings and configuration adapters keep their existing contracts. SQLite REAL affinity can normalize ordinary numeric input strings before reading; native values such as stored 2.5 remain allowed. It does not recover the original type once SQLite has normalized it.

stored_resolved_r additionally requires exact WIN/LOSS status and strictly positive/negative corresponding P&L. Summary and drift use this same rule. No geometry, broker fill or original-value authentication is inferred from numeric validity.

### Summary

All WIN/LOSS rows are inspected, including missing values. Invalid evidence aborts the summary with ValueError rather than returning a partial optimistic result. Censored/error outcomes remain outside resolved-performance totals. Existing empty-summary zero contract and status/candle/logic counts remain.

The existing finite_sum and finite_mean helpers preserve finite cancellation using math.fsum with high-precision Decimal fallback for intermediate overflow. Unrepresentable total R fails instead of producing non-standard JSON Infinity. Display rounding remains four decimals. Summary does not add closure timestamp/geometry requirements to historical fixtures; these still require independent evidence checks.

### Drift

Native outcome validation replaces float coercion. Invalid evidence anywhere in the selected pattern's resolved history quarantines the strategy before recent/baseline selection, including sparse evidence and old rows outside the windows. Existing aware timestamp, chronological ordering, outcome sign and as-of policies are unchanged. Valid recent/baseline comparisons remain identical.

### Portfolio

The row validation pass refuses non-native stored risk/P&L before computing approval. Native open-risk and risk-weighted weekly marks use finite sums with the same calendar cohort and conservative positive-EXPIRED exclusion. Weighted products must themselves be finite; the change does not invent arbitrary-precision exposure when a product is unrepresentable. Invalid evidence or aggregate overflow blocks approval and marks both financial aggregate metrics unknown (null). Diagnostic counts remain counts, not proof of usable evidence.

Valid plan/config rules, session limits, loss cooldown and exposure/weekly-loss thresholds are unchanged. Outcome sign, missing risk, unknown status and timestamp integrity checks remain. A read-validation failure does not rewrite rows or permanently quarantine an otherwise usable connection; persistent uncertain-transaction quarantine is a separate invariant.

## Validation and compatibility

36 new methods cover text/blob coercion, NULL/nonfinite/sign contradictions, all-or-nothing summary, catastrophic cancellation, intermediate/unrepresentable overflow, empty/native-affinity contracts, drift windows, invalid risk metrics, native valid metrics and read-only behavior. Full source, clean-stage and extracted-archive suites accompany the release. No inherited behavioral tests were removed, skipped or relaxed; only current-version strings were advanced. Python/JavaScript validation and exact archive payload checks are required.

Summary consumers must handle ValueError; drift consumers must respect quarantine; portfolio consumers must respect blocked decisions and null financial metrics. Never translate unknown or failed evidence to a healthy zero. No data repair or historical migration is performed.

## Remaining limitations and gates

- Numeric/status validation is not executable geometry, fill, trigger, horizon or P&L-source provenance authentication. Privileged coherent edits can remain undetected by these readers.
- Summary keeps existing historical timestamp semantics; drift and risk keep their own documented time policies. This release does not unify all evidence time contracts.
- Raw ERROR evidence can be corrupt and non-JSON-safe; censored outcomes are not resolved performance. Larger supplied excursion history remains caller evidence.
- Read queries are serialized for threads sharing the ledger; this is not a new cross-process multi-query read snapshot or cross-file transaction. Managed admission retains its existing writer transaction.
- No schemas changed (web/paper/tracker 4/3/3; OHLC manifest 1), no strategy/threshold/execution/dependency expansion. Existing backup, custom adapter, quarantine and shared live-MT5 SDK restrictions remain.
- Native Windows/Python 3.12/Tk/MT5, sustained concurrency, forced shutdown/WAL/coordinated restore and intended-broker demo-shadow validation remain pre-enhancement gates. Synthetic passes do not certify live fills or profitability.
