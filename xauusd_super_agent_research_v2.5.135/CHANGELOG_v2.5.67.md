# v2.5.67 — Local candle arithmetic and consumed-input integrity

- Removed synthetic shared candle-range and wick/body denominator floors; measured zero range remains zero with explicit finite ratios.
- Fixed pin-bar comparison precision loss and overflow-prone body midpoint calculations in two-/three-candle rules.
- Added real scalar price validation and normalized conversion failures.
- Captured and validated all six consumed local rows before evaluating the 40 rules, including prior trend endpoints.
- Preserved names, scores, thresholds, lookback and explicit Four-Price Doji tolerance; retained None/empty no-evidence behavior.
- Added 30 regressions; 2,284 total tests pass. Prior test changes only update build identity.
- No database migration, history rewrite, trading strategy enhancement or execution capability added.

Measured range changes new evidence, including new ledger writes. Old persisted evidence is not rewritten. Local rules do not validate bar freshness/finality; float-resolution and explicit price-tolerance limits remain. See the audit report before replay and intended-broker Windows/MT5 shadow testing.
