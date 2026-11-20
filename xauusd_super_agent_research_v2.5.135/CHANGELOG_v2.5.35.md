# v2.5.35 — Snapshot publication, cadence and MTF source integrity

Maintenance only. No strategy, dependency or automatic-execution capability added.

- Snapshot checksum verification and CSV parsing use the same single-read byte snapshot. Replacing the CSV after verification can no longer substitute different parsed data.
- Snapshot manifests reject boolean schema versions, duplicate/non-finite JSON, invalid digests/timestamps, portable unsafe filenames, symlink CSVs and contradictory row/count/range diagnostics. verify=False remains an explicit checksum opt-out, not a structure/type/quality bypass.
- Publication uses content-addressed CSV generations plus an atomically replaced manifest pointer. Failed CSV/manifest replacement preserves the previous committed snapshot. Old generations remain retained; no automatic garbage collection is performed.
- The v2.5.34 exact-byte OHLC parser is extracted into research_ohlc.py and shared by CLI/snapshots without importing strategy/MT5 code into the utility parser. research_backtest.load_ohlc remains available as a re-export.
- DataQuality adds invalid_price_types and off_cadence_intervals. NaT/submicrosecond indices and ambiguous columns are refused; bool/temporal/nonscalar prices cannot masquerade as numeric evidence. Quality counters/allow_missing require genuine nonnegative integers.
- Shorter/nonintegral UTC steps cannot be labeled as a longer declared timeframe. Whole missing slots remain diagnostic in CLI/snapshot/MTF paths, not silently filled; assert_usable still enforces its caller-supplied gap allowance.
- The weekend-gap heuristic no longer labels multiweek Friday-to-Sunday/Monday gaps as one scheduled closure; it is bounded to four days and remains a heuristic, not an exchange calendar.
- MTF construction validates/copies source frames. Base histories must match a contiguous normalized source window (including train/test windows). Substituted/dropped rows and boolean/complex coercion cannot pass source comparison. Timestamp units normalize semantically to UTC microseconds.
- Auxiliary archives are validated once at construction and sliced by close cutoff without full revalidation on every decision. Standalone closed_history validates its own source/cutoff. Unclosed H1 bars remain excluded.

## Compatibility and upgrade
1117 tests pass, including 42 new regressions. Python AST/compile: 134 files; JavaScript: 2 standalone + 5 inline bundles. Database schemas stay web/paper/tracker 4/3/3. OHLC snapshot manifest schema remains 1, with additive diagnostics/source_timezone metadata.

New CSV names are TF.<sha256>.csv, not a newly overwritten TF.csv. Always read manifest.file or use load_snapshot. Existing valid schema-1 basename snapshots remain supported. Legacy files are not deleted. Old generation retention/orphans after interrupted publication require a deliberate storage/cleanup policy; do not delete a generation still referenced by a manifest or reader.

Stop all launchers and back up/preserve the complete history/audit/risk/ownership set before code replacement. Wrong cadence/NaT/overprecision/corrupt legacy metadata now fails explicitly; reconcile against verified source data, not guessed offsets, fabricated diagnostics or resampling to hide a mismatch.

MTF caller frames are copied for normalized market evidence. Histories must be real contiguous source windows; additional derived columns are allowed. Do not mutate engine.frames directly; construct a new instance when changing verified source data. Intraday and daily/weekly checks assume fixed UTC durations; broker DST/session schedules need explicit reconciliation rather than an implicit exception.

Hash/geometry/cadence checks do not authenticate broker data, prove candle finality, identify every mislabeled aggregate or validate gap/calendar completeness. Native Windows/MT5/Tk, concurrent operational soak, forced-kill/WAL recovery and out-of-sample broker evidence remain enhancement gates. Live MT5 SDK backtesting remains intentionally disabled.
