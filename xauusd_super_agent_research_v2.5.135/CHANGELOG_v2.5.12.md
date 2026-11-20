# Changelog — v2.5.12

## Fixed

- Added cross-process locking around audit-log hash-chain verification and
  append operations.
- Added a consistent SQLite backup before an existing paper ledger is migrated.
- Changed drift monitoring from all-history aggregation to a bounded recent
  window, with prior-window baseline statistics and changes.
- Added non-secret MT5 provider, broker, server, terminal-build, and symbol
  identity to portable export provenance.
- Added explicit per-timeframe closed-candle cutoffs to portable exports and
  normalized every cutoff to UTC before aggregate comparison.
- Rejected blank export symbols and invalid source-metadata containers.
- Revalidated trade-radar candle frames at the consumer boundary.
- Rejected malformed optional analytical packet roots and timeframe rows.
- Rejected nested NaN and Infinity values before packet ingestion.
- Rejected unknown Fibonacci, FVG, block, raid, displacement, cluster, and RSI
  direction labels instead of silently treating them as bearish.
- Rejected nonpositive packet current-price and ATR values.

## Validation

- 250 unit and regression tests passed.
- Full Python compilation passed.
- Bundled JavaScript syntax check passed.
- No automatic order-execution capability was added.
