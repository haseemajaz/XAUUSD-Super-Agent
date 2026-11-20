# Changelog — v2.5.9

## Closed-candle export validation

- Export frames must be non-empty DataFrames with timezone-aware, unique,
  chronological timestamps.
- Every exported candle reuses strict finite/positive OHLC geometry validation.
- Export volume must be finite and nonnegative.
- Candle and signal price levels retain up to eight decimal places instead of
  being forced to two.
- Signal group timeframe must match the signal timeframe.
- Signal timestamp, confidence, levels, directional geometry, and key levels
  are validated before export.

## Paper-ledger write validation

- Signal writes validate symbol, aware timestamp, BUY/SELL side, confidence,
  finite levels, directional geometry, and boolean approval.
- Signal context uses strict JSON and rejects NaN/Infinity.
- Paper opens validate positive entry/stop/target/lots, nonnegative risk, and
  executable directional geometry.
- Check updates validate positive price, nonnegative finite MFE/MAE, and action.
- Trade closes accept only `WIN`, `LOSS`, `EXPIRED`, or `ERROR`, with validated
  exit price, P&L, excursions, and reason.
- Trade events require a non-empty event type.

## Performance accounting

- Paper-ledger summary counts only resolved `WIN` and `LOSS` records.
- `EXPIRED` and `ERROR` P&L no longer enter completed count, total R, or
  expectancy.

## Verification

- Added 7 focused regression tests.
- 219/219 tests pass.
- Python compilation passes.
- No automatic execution capability was added.