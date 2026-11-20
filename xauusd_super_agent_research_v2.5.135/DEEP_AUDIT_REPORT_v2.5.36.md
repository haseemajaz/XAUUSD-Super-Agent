# Deep audit — v2.5.36

## Scope and method

This bounded maintenance pass follows v2.5.35's OHLC snapshot/cadence audit. It traced `tick_replay_cli.load_ticks`, direct `validate_ticks`, replay configuration, expiry accounting, numerical output and JSON publication. Portable web snapshots/configuration fingerprint code was also inspected, but is not certified by this pass. No strategy expansion, broker connection or order execution was performed.

Twenty new regression methods exercise CSV headers/shape/clocks/quotes, exact-byte provenance, stable equal-time ordering, direct coercion and timestamp guards, finite configuration, unavailable entries, incomplete/covered horizons, early targets, precision, arithmetic/executable-price failures and atomic publication failure. Running this suite against v2.5.35 produced 38 assertion failures and 3 errors across its subcases. These counts are test outcomes, not 41 independent defects; some tests express new stricter contracts/provenance fields. Existing build-identity assertions were updated for v2.5.36, not weakened.

## Confirmed failure classes and corrections

1. Pandas guessed naive/numeric CSV time and accepted fractional epoch milliseconds. Distinct timestamp meanings could therefore be conflated. Explicit offset ISO or genuine integer milliseconds are now required; dual clocks are intentionally ambiguous and refused.
2. Duplicate/alias headers and surplus CSV fields could be interpreted silently; empty or invalid quote data reached downstream stages. One exact-byte strict parser validates headers, row widths and executable bid/ask geometry before returning a frame.
3. Direct `astype(float)` allowed boolean/numpy complex conversion and gave poorly scoped failures on malformed objects/columns. Typed scalar guards and finite-number conversion now fail explicitly; equal-time input order is preserved rather than fabricated.
4. Stop/target could be NaN/infinite/nonpositive/boolean, especially when no entry tick bypassed their validation. Those configurations are now rejected before selecting entries. Slippage and derived executable prices/ratios are checked too.
5. An explicit horizon later than the last supplied tick previously manufactured a completed TIME outcome from incomplete evidence. Unresolved hypotheses now stay censored with no realized P&L; genuinely observed stop/target outcomes remain valid.
6. Hard-coded rounding changed source entry/exit prices and small-risk P&L. Output now retains binary floating-point calculation precision. This is not arbitrary precision or proof of broker tick-size compliance.
7. CLI output used truncating non-atomic writes and permissive JSON. Strict serialization plus the existing fsync/atomic replacement helper preserves the previous complete output under a failed commit. This is single-file replacement, not a multi-file transaction or certified power-loss recovery.

## Validation

The full regression suite, syntax checks and clean extracted-package execution are recorded in VALIDATION_REPORT_v2.5.36.txt and release QA. The intended total is 1,137 tests (1,117 inherited plus 20 new), 135 Python files and 2 standalone JavaScript files plus 5 inline bundles. Only successfully completed runs are reported in the handoff.

## Compatibility and remaining gates

Use one reconciled CSV clock. Explicit UTC is not a substitute for discovering the broker's actual timestamp convention. Source hashes describe consumed bytes; they do not authenticate feeds, finality or coverage. CSV input is read into memory; unbounded-file throughput/security certification is not part of this pass.

An archive reaching the requested cutoff does not prove that all intervening ticks were captured. Existing covered TIME exits value the latest available quote at/before cutoff, not a guaranteed fill then. Equal-millisecond ordering relies on source row order. Commissions, swaps, partial fills, market depth, broker latency and empirical slippage remain outside this replay model. No profitability conclusion is drawn.

Native Windows/Python/Tk/MT5 startup, reconnect, rollover/DST, spread spikes, frozen signal/demo-fill comparisons, multi-process operational soak and forced-shutdown/WAL/backup recovery remain required before enhancements. DB schemas stay 4/3/3; histories/ownership/audit/risk anchors must be preserved. Live MT5 SDK backtesting stays disabled. No claim is made that all bugs are removed.
