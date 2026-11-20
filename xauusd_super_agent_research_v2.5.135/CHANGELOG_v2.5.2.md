# Changelog — v2.5.2

## Backtest correctness

- Censored expired observations are excluded from completed-trade win rate,
  expectancy, P&L, drawdown, strategy statistics and equity curves.
- Backtest output now reports both `all_records` and completed
  `total_trades`.
- Signal deduplication now suppresses only overlapping detections; the same
  valid setup may recur after the forward horizon.
- First-bar exits now report one bar held rather than zero.
- Legacy scan failures emit rate-limited operational warnings.
- Regime detection validates finite OHLC geometry and no longer uses an
  absolute, price-scale-specific ATR threshold.
- Backtest analytics use UTC timestamps.

## Outcome and execution integrity

- Live BUY outcomes use bid and SELL outcomes use ask, with safe compatibility
  fallback for historical rows lacking valid sides.
- MT5-bar and live-tick resolution include the boundary observation in MFE and
  MAE.
- Live resolution records the actual exit tick position, not the size of the
  fetched batch.
- Resolver degradation emits a rate-limited warning before tick fallback.
- Profit factor is `null` when there are no gross losses instead of an
  arbitrary huge finite value.
- Database analytics and exports use UTC timestamps.

## Signal and API fixes

- Removed a malformed VWAP expression that raised inside a broad handler and
  silently prevented VWAP signals from being emitted.
- Pattern and confluence helpers remain importable without MetaTrader 5.
- Confluence language is advisory and requires risk review rather than
  instructing full-size execution.
- API state preserves broker-native bid, ask and spread precision.
- The generic position-size endpoint identifies its model and warns that
  broker contract/tick/currency specifications must be verified.
- Malformed confluence inputs emit a rate-limited warning.

## Validation

- Added 11 regression tests covering censored analytics, recurring setups,
  first-bar duration, scale-independent regime checks, Monte Carlo validation,
  executable-side tick resolution, excursions, undefined profit factor,
  advisory confluence wording and VWAP output.
- 163/163 tests pass.
- Python package compilation passes.
- No automatic order execution capability was added.