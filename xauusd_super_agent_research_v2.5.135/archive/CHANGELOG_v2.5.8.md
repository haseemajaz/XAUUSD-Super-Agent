# Changelog — v2.5.8

## Candle and export integrity

- Candle feature extraction requires finite, positive OHLC and valid high/low
  geometry.
- Paper-ledger candle volume must be finite and nonnegative.
- Atomic JSON persistence rejects NaN and Infinity instead of emitting
  non-standard JSON.
- Failed strict JSON writes still remove their temporary files.

## Drift monitoring

- Drift statistics include only resolved `WIN` and `LOSS` rows.
- `EXPIRED` and `ERROR` records no longer dilute win rate or expectancy.
- Drift configuration validates positive integer support, finite expectancy,
  and a 0–100 win-rate threshold.
- Non-finite completed aggregates trigger quarantine.
- Drift reads use the ledger lock.

## Forward-demo evidence

- Evidence reports verify audit JSON, record hashes, and chain continuity
  before using events.
- Outcomes attached to blocked signals are rejected as data-integrity errors.
- Completion rate uses approved signals as its denominator.
- Direct report configuration validates positive outcome floor, nonnegative
  finite drawdown limit, and a 0–1 concentration limit.
- Demo-report test fixtures now use authentic chained audit records.

## Verification

- Added 8 focused regression tests.
- 212/212 tests pass.
- Python compilation passes.
- No automatic execution capability was added.