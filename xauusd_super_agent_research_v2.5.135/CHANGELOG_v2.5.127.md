# v2.5.127 — clear stored-outcome states and readable breakdowns

## Fixed
- Failed/loading reads no longer leave prior numeric results visible.
- Empty/pending-only snapshots no longer appear as zero-valued performance.
- HTTP failures, malformed JSON and incomplete displayed fields are unavailable states.
- Null profit factor is Not defined; a real zero remains 0.00.
- Missing generation time cannot retain the previous snapshot's timestamp.
- Shared single-flight loader and callback-generation guard prevent overlapping refresh output.

## Visual and usability improvements
- Clear stored-research-outcomes title, readable caveats/status, larger values and responsive cards.
- Full strategy/observation names, labelled grade/timeframe/outcomes and literal-text safety.
- Existing grade/timeframe/recent-observation renderers now receive their server data.
- Absent Monte Carlo data hides the empty simulation panel.
- Explicit loading state, disabled repeated Refresh, live status/busy semantics and existing sidebar navigation retained.

## Boundaries
Only dashboard presentation/loading, build identity, tests and release/help documentation changed. No backend research algorithm, API, live-feed freshness gate, risk rule, launcher or order/execution path changed. Refresh reads stored observations; it does not start a live backtest. Execution remains disabled. See the audit report for test coverage and open Windows/MT5/broker acceptance.
