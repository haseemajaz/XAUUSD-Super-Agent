# Changelog — XAUUSD v1.1.1

Audited patch release for v1.1.0.

## Correctness fixes

- Flat-price RSI now resolves to neutral 50 instead of oversold 0.
- Equal-high/equal-low liquidity shelves retain their swept or
  swept-and-reclaimed state after the raid candle.
- Volume-profile value areas now expand contiguously from the point of control
  instead of spanning disconnected high-volume islands.
- EMA/SMA 200 research requires sufficient warm-up history; under-warmed
  timeframes are skipped rather than published.
- Risk sizing rejects negative/non-finite inputs and invalid persisted equity
  anchors.
- The legacy web sizing endpoint now uses explicit pip size, pip value, and
  broker volume constraints and never forces a minimum lot above the budget.

## Runtime and safety fixes

- Signal clicks no longer throw when the optional position-sizing widget is
  absent from the compact dashboard.
- MT5 availability detection is no longer conflated with pattern-module import
  failures.
- The web server binds to localhost by default. LAN exposure now requires an
  explicit `XAUUSD_HOST` setting.
- Scanner diagnostics report the correct timeframe denominator and required
  history.

## Validation

- Added regression tests for flat RSI, persisted liquidity sweeps, negative
  spreads, and invalid saved daily anchors.
- Full unittest, Python compile, embedded-JavaScript syntax, and package
  integrity checks pass.