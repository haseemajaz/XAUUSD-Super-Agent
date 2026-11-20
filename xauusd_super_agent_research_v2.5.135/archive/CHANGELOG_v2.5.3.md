# Changelog — v2.5.3

## Detector freshness

- Candlestick detection now evaluates only the latest closed bar. Historical
  matches are no longer attached to the current price and timestamp.
- Session-dependent detectors derive UTC time and weekday from the evaluation
  bar, not the computer clock.
- Session detectors return no time-based signal when the input lacks a
  datetime index rather than inventing current-time context.

## Session-range correctness

- Asian ranges are limited to the one session associated with the evaluation
  bar.
- New York logic uses only the same-day London session.
- Asian Range Fade uses actual UTC Asian bars instead of selecting the
  smallest recent candle ranges.
- Directional score percentages now sum to 100.
- Removed direct “execute now” and “full size” language from time-window
  outputs; session membership still requires confirmation and risk gates.

## Embedded historical evidence

- Sparse historical pattern samples return an explicit unsupported result
  instead of a fabricated 50% win rate.
- Sparse samples receive no confidence boost and notes disclose completed
  support.
- Historical stop construction uses ATR available at each historical bar,
  eliminating current-ATR leakage.
- Momentum-shift names, notes and strong-run bonuses now use the correct prior
  bull/bear count.

## Persistence and resolution

- Valid MT5 bars that do not hit a boundary now fall through to executable
  live ticks instead of suppressing tick resolution.
- MFE/MAE accumulated from bars is retained through tick fallback.
- Setup persistence rejects missing, non-finite, nonpositive or directionally
  invalid price geometry.
- Tick persistence rejects non-finite, negative and crossed quotes.
- Malformed legacy pending rows are warned and skipped safely.

## Validation

- Added 8 focused regression tests.
- 171/171 tests pass.
- Python compilation passes.
- No automatic execution capability was added.