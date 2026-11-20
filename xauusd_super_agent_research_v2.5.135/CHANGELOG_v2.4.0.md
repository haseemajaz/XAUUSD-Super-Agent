# Changelog — v2.4.0

## Backtest and walk-forward accuracy

- Added bounded decision ranges to the event backtester so a test fold can
  retain earlier bars strictly as warm-up.
- Corrected walk-forward boundary handling: the last training close may
  generate an entry at the first test open.
- Added `structural` entry-level mode and made it the research CLI default.
  Structural stops and targets no longer move merely because the next open
  differs from the signal close.
- Added optional per-bar full-spread input, explicit conservative/optimistic/
  skip same-bar policies, and MAE/MFE plus realized-cost fields.
- Added one-standard-error threshold selection with a 20-trade minimum and
  explicit sparse-fold fallback diagnostics.
- Added calibration sample sizes and 90% Wilson uncertainty intervals.
  Walk-forward research uses the lower bound by default.

## Trade logic and signal quality

- Added `trade_logic.py`, a transparent hierarchy of geometry, R:R, spread,
  session, volatility, MTF, news, independent-vote and cost-adjusted EV checks.
- Kept evidence score separate from calibrated probability. Detector
  confidence is never treated as a win probability.
- Integrated hard trade-logic vetoes and the full decision record into scanner
  audit lineage. Missing calibration remains visible and prevents EV claims,
  but does not fabricate a probability.
- Changed HTF RSI handling from automatic overbought/oversold reversal to
  directional momentum evidence; range reversals remain separate playbooks.
- Removed the absolute ATR > 50 volatility rule, which was not scale- or
  timeframe-stable.
- Strengthened Donchian breakouts with ATR penetration and close-location
  tests, and liquidity sweeps with minimum ATR excursion.

## Gold context, feed, and calendar correctness

- Replaced fixed inverse DXY/real-yield directional assumptions with optional
  supplied 60-day rolling gold correlations and a materiality threshold.
- Preserved native broker quote precision instead of rounding every XAUUSD
  symbol to two decimals.
- Made tick and bar timestamps explicitly UTC-aware and retained millisecond
  tick time.
- Classified Friday-to-Sunday/Monday closures separately from missing bars.
- Made London/New York sessions and opening windows DST-aware.

## Validation

- Expanded the suite from 115 to 128 tests.
- Added regression coverage for structural levels, dynamic spreads, bounded
  signal history, calibration uncertainty, conservative EV, weekend closures,
  rolling-correlation macro logic, and DST-aware sessions.

The application remains advisory research/shadow software. No automatic order
execution was added, and these engineering changes do not establish an edge.