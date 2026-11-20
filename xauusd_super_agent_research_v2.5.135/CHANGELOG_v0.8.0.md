# XAUUSD Super Agent Research v0.8.0

## Opportunity Radar

- Added `opportunity_radar.py`, a closed-candle engine that converts nearby
  support/resistance zones into two-sided rejection and breakout/retest plans.
- Added lifecycle states: `WATCHING`, `ARMED`, `TRIGGERED`, `RETEST PENDING`,
  and `EXPIRED/INVALIDATED`.
- Added clustered price zones using swing points, Donchian/range boundaries,
  and round-number references.
- Added transparent zone-strength scoring with touch saturation, rejection,
  recency, source confluence, freshness, and repeated-test penalties.
- Added EMA100 value, slope, side, and ATR-normalized distance as context.
- Added normalized broker tick-volume ratio, z-score, percentile, and activity
  label. Tick volume is explicitly not represented as centralized volume.
- Added qualitative breakout likelihood. Numeric probability is intentionally
  withheld until walk-forward calibration supports it.
- Added trigger, entry zone, invalidation, target, estimated R:R, distance in
  ATR, and estimated candles-to-zone.
- Added state-change events so alerts do not repeat on every scan.

## Dashboard and operations

- Added a dedicated Radar tab with clear scenario cards and state hierarchy.
- Updated the System Readiness version and controls.
- Extended `/api/state` with `opportunities` and `opportunity_events`.
- Extended `/api/system/status` with visible opportunity count and radar
  protections.
- Preserved the existing live-signal lifecycle: stale, stopped, target-passed,
  badly adverse, and poor live-R:R signals remain hidden.

## Safety and validation

- Automatic order execution remains disabled.
- Radar scenarios do not bypass news, spread, freshness, geometry, reward/risk,
  daily-loss, or portfolio controls.
- Added deterministic unit coverage for zone clustering, scenario output, and
  state-change alert deduplication.
- Full suite: 44 tests.