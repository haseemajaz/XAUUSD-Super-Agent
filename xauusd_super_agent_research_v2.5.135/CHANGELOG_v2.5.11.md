# Changelog — v2.5.11

## Opportunity geometry

- Breakout scenarios use an opposing structural target only when that target
  is beyond the entry in the scenario direction.
- Directional reward replaces absolute target distance, preventing wrong-side
  targets from appearing profitable.
- Opportunity trigger, entry, invalidation, target, current-price, and distance
  values retain source precision.
- Invalid opportunity limits, duplicate timeframe lists, and invalid current
  prices are rejected.

## Trade-radar integrity

- Candidate side, readiness, price, trigger, stop, and target values are
  validated.
- Wrong-side stop and target geometry produces explicit blockers.
- Reward/risk uses directional reward and returns zero for a target behind the
  trigger.
- Setup-specific candle blockers no longer leak into unrelated candidates.
- Candidate identifiers use preserved trigger precision instead of a
  two-decimal collision key.
- Invalid candidate limits are rejected.

## Candle and event integrity

- Candle-matrix frames require an aware, chronological, unique DatetimeIndex.
- All OHLC rows must be numeric, finite, positive, and geometrically valid.
- Duplicate required timeframes are rejected.
- Unknown candle-gate directions are rejected instead of becoming sells.
- A scenario disappearing from a rank-limited list is now
  `NO_LONGER_RANKED`, not `EXPIRED/INVALIDATED`.
- Lifecycle market prices retain source precision in the live API.

## Verification

- Added 11 focused regression tests.
- 242/242 tests pass.
- Python compilation passes.
- No automatic execution capability was added.