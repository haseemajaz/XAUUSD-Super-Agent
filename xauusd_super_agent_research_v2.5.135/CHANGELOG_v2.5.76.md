# v2.5.76 — shared statistics and drift integrity

- Shared finite means sum exact binary-float operands and round after division, avoiding double-rounded threshold decisions. Nonzero means that underflow to zero fail explicitly; genuine zero and representable subnormal means remain valid.
- Profit factor divides exact gross gains by exact gross losses, avoiding per-observation scaling errors and silently zeroed positive ratios. No-loss None, loss-only zero and finite ratios with overflowing gross sums are preserved. Unrepresentable final ratios fail explicitly.
- Shared numeric boundaries reject complex, array/container, boolean and temporal evidence instead of coercing it. Numeric text, Decimal, Fraction and finite NumPy real scalar adapters remain supported; stored SQLite evidence remains strict.
- Drift count arguments consistently require genuine integers and accept NumPy integers. Thresholds use the shared real-scalar boundary. Unrepresentable recent or baseline means quarantine rather than appearing healthy or escaping as an uncaught arithmetic error.
- Report and backtest consumers use their existing fail-closed paths. No historical reports, ledgers or models are rewritten; no strategy tuning or enhancement is added.
- 38 new regression/control methods; 2,747 tests pass on final source, clean stage and exact final ZIP extraction. All retained tests are unchanged except three build-identity expectations.
- 527 successful synthetic comparisons per version. All execution, calibration and tick outputs are identical. One detector shelf price/distance and 72 raw walk-forward profit factors change by verified arithmetic corrections; selections, summaries and timing are unchanged in these fixtures.

Read DEEP_AUDIT_REPORT_v2.5.76.md and VALIDATION_REPORT_v2.5.76.txt. Back up evidence and extract fresh. Real broker replay and native Windows/MT5 shadow acceptance remain open gates.
