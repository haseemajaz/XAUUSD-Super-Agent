# Changelog — v2.5.10

## Release-readiness integrity

- Invalid, negative, non-finite, or zero-denominator market-cost inputs fail
  closed rather than producing a zero spread/ATR ratio.
- Missing session, volatility, and higher-timeframe evidence can no longer
  produce a release candidate.
- Empty multi-timeframe evidence is explicitly `UNKNOWN`.
- Multi-timeframe direction accepts only `LONG` or `SHORT`.
- Volatility and multi-timeframe inputs validate numeric, finite, positive
  prices and OHLC geometry.

## Gold-context integrity

- Gold-context freshness must be a positive finite duration.
- Volume and put/call ratios must be nonnegative.
- COT and IV percentiles must be between 0 and 100.
- Rolling correlations must be between -1 and 1.
- CSV observations outside those domains are treated as missing; invalid
  direct `GoldContext` objects are rejected.
- Technical close series must contain finite positive numeric prices.

## Signal precision

- Core, playbook, and experimental signal constructors preserve source entry,
  stop, and target precision.
- Dynamic ATR stop/target adjustment no longer rounds trading levels to two
  decimals.
- The live signal API preserves pattern price precision.
- Display-only rounding remains separate from trade-level calculations.

## Verification

- Added 12 focused context, malformed-data, and precision regression tests.
- 231/231 tests pass.
- Python compilation passes.
- No automatic execution capability was added.