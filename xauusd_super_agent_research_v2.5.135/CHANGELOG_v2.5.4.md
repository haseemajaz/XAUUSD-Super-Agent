# Changelog — v2.5.4

## Scoring semantics and geometry

- Renamed the legacy heuristic output from `Win Probability` to
  `Directional Score`; it remains a score, not a calibrated forecast.
- Pattern R:R now returns zero for neutral signals or directionally invalid
  stop/entry/target geometry.
- The server recognizes both the corrected label and historical records using
  the old label.

## Signal filtering and level integrity

- Signal deduplication now honors its configured window instead of always
  using a hard-coded 15-minute bucket.
- Deduplication normalizes aware and naive evaluation times to UTC and
  validates window configuration.
- The signal filter no longer overwrites lower-timeframe structural levels
  with H1 ATR-derived levels.
- Structural invalidation and target levels now survive qualification for the
  broker-aware risk gate.

## Trade-gate validation

- Non-finite or negative spread, slippage, and ATR inputs now create an
  explicit blocker instead of being silently clamped.
- Invalid calibration sample counts are blocked without raising.
- Reversed tick-replay entry/exit horizons raise a deterministic validation
  error.

## Backtest execution

- BUY sell-limit targets cannot fill below their target after exit costs.
- SELL buy-limit targets cannot fill above their target after exit costs.
- Entry costs remain represented, while target exits preserve legal
  limit-order price behavior.

## Quote precision and validation

- Shared API state preserves the full mid-price float, matching the prior
  bid/ask/spread precision fix.

## Verification

- Added 8 focused regression tests.
- 179/179 tests pass.
- Python compilation passes.
- No automatic execution capability was added.