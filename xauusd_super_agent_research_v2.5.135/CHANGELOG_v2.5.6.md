# Changelog — v2.5.6

## Signal lifecycle

- Directional signals require valid signal and evaluation timestamps.
- Future-dated signals are rejected instead of being clamped to zero age.
- Unsupported timeframes fail explicitly rather than inheriting a three-minute
  default.
- Lifecycle R:R and adverse-move thresholds are normalized and validated
  before comparisons.

## Portfolio risk

- Portfolio configuration validates finite positive limits, nonnegative
  cooldown, and positive integer count limits.
- Incoming plan risk percentage must be finite and nonnegative.
- Open or completed ledger rows with missing/negative risk percentage block
  portfolio approval instead of undercounting exposure or weekly loss.

## Paper ledger state transitions

- Opening the same signal twice returns no new trade instead of returning an
  existing row as if insertion succeeded.
- Paper trades can only be checked or closed while `OPEN`.
- A repeated close cannot rewrite the final status, price, P&L, or reason.
- Re-recording a signal updates its latest approval decision and context.
- Paper-trade opening verifies that the persisted signal is currently
  approved.
- Open-trade and summary reads use the ledger lock.

## Audit and news inputs

- Audit payloads cannot override event time, event type, rule version, or hash.
- Audit JSON rejects NaN and Infinity.
- Audit event type and payload shape are validated.
- News windows must be finite and nonnegative.
- News events and evaluation timestamps receive explicit type/timezone checks.

## Verification

- Added 8 focused regression tests.
- 196/196 tests pass.
- Python compilation passes.
- No automatic execution capability was added.