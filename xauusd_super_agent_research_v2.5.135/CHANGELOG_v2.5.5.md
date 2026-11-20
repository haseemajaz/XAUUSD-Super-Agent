# Changelog — v2.5.5

## Calibration integrity

- Calibration prediction rejects non-finite confidence instead of silently
  selecting the lowest bin.
- Calibration fitting rejects confidence outside the configured edge range
  rather than dropping the row while support counts still include it.
- Wilson interval parameters require finite positive `z` and a nonnegative
  integer minimum sample count.
- Hierarchical calibration requires a positive integer group-support floor.

## Data quality and snapshots

- Data-quality inspection explicitly counts non-finite OHLC rows.
- `assert_usable` blocks non-finite and empty datasets.
- Snapshot loading validates schema version and requested timeframe.
- Snapshot manifest filenames must be local basenames; path traversal is
  rejected before file access.

## Walk-forward and event-backtest validation

- Chronological fold sizes and steps must be true integers; booleans and
  fractional values are rejected.
- Walk-forward confidence candidates must be unique finite values in 0–100.
- A supplied zero or malformed declared-trial count is rejected instead of
  silently falling back.
- Minimum calibration probability and selection sample floors are validated.
- Event-backtest warm-up, holding horizon, calibration support, confidence,
  probability, lot size, and contract size receive explicit range and
  finiteness validation.

## Broker-risk validation

- Risk configuration is validated when the manager is constructed.
- Risk percentage, daily-loss limit, spread limits, R:R, grade policy, and
  spread-risk policy cannot be malformed or non-finite.
- Broker point, stops level, and volume limit must be finite and nonnegative.
- Estimated executable entry must remain between stop and target after spread;
  otherwise the plan is blocked.

## Verification

- Added 9 focused regression tests.
- 188/188 tests pass.
- Python compilation passes.
- No automatic execution capability was added.