# Changelog — v2.5.1

## Correctness fixes

- Fixed event-backtest win rate to divide by completed finite outcomes rather
  than all records, including censored records.
- Split point calibrated probability from the conservative decision lower
  bound. Brier, log-loss and reliability reports now score the point forecast.
- Added calibration sample-count enforcement so sparse/global prior-only
  estimates cannot release test signals.
- Added calibration input validation; strings such as `"False"` are no longer
  truthy wins.
- Corrected tick take-profit execution: a limit target is not worsened by the
  configured market-order slippage amount.
- Corrected broker minimum-distance checks to use estimated executable entry,
  not the signal mid price.
- Persisted final MFE and MAE when paper trades close.

## Data and runtime safety

- Added timezone-aware, finite, positive and valid-geometry OHLC validation.
- Invalid configured or per-bar spreads now fail visibly instead of silently
  falling back.
- Added validation for holding period, warm-up, lot, contract, commission,
  calibration support, fold size, step size and calibration-bin inputs.
- MT5 symbol resolution and ticks now reject stale timestamps, crossed quotes
  and non-finite bid/ask values.
- Feed health now uses the broker tick timestamp rather than scanner polling
  time and detects future timestamps.
- Signal lifecycle age calculations normalize UTC instead of stripping
  timezone information.
- Portfolio cooldown logic normalizes timestamps to UTC and rejects naive
  evaluation times.
- News windows and demo statistical helper parameters are validated.
- Replaced a silent scanner database-write failure with a rate-limited warning.

## Compatibility and validation

- Kept pandas 2.0 compatibility by avoiding the newer DataFrame-wide `map`
  API.
- Added 12 regression tests; 152/152 tests pass.
- No automatic execution capability was added.