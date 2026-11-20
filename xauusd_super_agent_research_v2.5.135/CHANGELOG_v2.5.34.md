# v2.5.34 — Research inputs, calendar wiring and scoring integrity

Maintenance only. No strategy, new dependency or automatic execution capability.

- Research OHLC CSVs are read as a single exact snapshot. Duplicate/ambiguous/empty headers, multiple time aliases, malformed quoted rows, wrong column widths, empty data and duplicate UTC bar instants are rejected rather than silently renamed/overwritten.
- Bar opening times require explicit-offset ISO timestamps at microsecond resolution or coarser. Naive/epoch/NaT input and precision truncation are rejected. Valid unsorted data remains supported, with UTC sorting disclosed in provenance.
- Base and higher-timeframe OHLC prices must be finite, positive and geometrically valid. Optional Volume/Spread and explicitly requested custom spreads must be finite and nonnegative. A requested missing spread column is now an error instead of constant-cost fallback.
- Timeframe names are canonicalized; duplicate base/additional declarations cannot overwrite frame maps. Invalid declarations are rejected before loading files. Exact per-frame CSV hashes, ordering and timestamp semantics are recorded.
- --news-calendar is honored in single-timeframe research as well as MTF research. The single-frame gate evaluates the decision bar's close before detectors, without introducing MTF filtering/routing into that path. Explicit missing calendar files are refused.
- Shared stored timestamp parsing rejects overprecision in comma, compact-clock and fractional minute/hour syntax before Python can truncate it. Valid microsecond legacy forms and existing canonical IDs remain supported.
- Calibration scoring rejects malformed/missing/non-finite/out-of-range rows explicitly instead of silently shrinking the sample. Boolean probabilities and invalid/boolean bin counts are refused; valid scoring formulas/endpoint clipping are unchanged.
- Research JSON publication uses the shared strict atomic writer. Replacement failure or non-finite result payload leaves previous evidence intact. CWD-relative input/output semantics are preserved.
- CLI negative declared-trials is refused; the documented 0=>automatic-candidate-count mapping is explicit and tested.

## Compatibility / upgrade
1075 tests pass, including 45 new regression methods. Python syntax/compile: 132 files; JavaScript: 2 standalone + 5 inline bundles. Database schema versions remain web/paper/tracker 4/3/3.

Stop all launchers and back up/preserve the entire coordinated history/audit/risk/ownership set. Do not delete evidence to bypass validation errors. Naive times need source-verified offsets/DST, not an assumed host timezone or blindly appended Z. Overprecision stored rows need explicit reconciliation; do not truncate distinct instants into one identity.

CSV timestamps use YYYY-MM-DD[T or space]HH:MM[:SS[.fraction]] followed by Z or +/-HH:MM (up to six fractional digits; quoted comma fractions also work). Numeric epoch timestamps/other formats need deliberate conversion. Exactly one time/datetime/date column is allowed. Header names are trimmed and case-insensitive for standard fields. Additional named columns remain preserved. Missing intervals remain reported rather than filled or automatically rejected.

Report provenance adds source_frames and calendar requested/availability/coverage-policy fields. Hashes establish byte consistency, not broker authenticity, cadence, candle finality or full calendar coverage. Calibration scoring now raises ValueError for any bad row; reconcile inputs instead of reporting a cleaned denominator without exclusions.

No strategy expansion is authorized by these tests. Native Windows/MT5/Tk shadow, broker fills, concurrency/recovery, point-in-time training and complete calendar evidence remain required. Live MT5 backtesting stays disabled for shared SDK ownership safety.
