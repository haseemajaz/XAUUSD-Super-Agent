# Deep Software Audit — v2.5.8

## Outcome

This audit focused on whether malformed market data or unauthenticated evidence
could enter research decisions and acceptance reports. Nine related integrity
issues were fixed.

## Fixed findings

### Market-data inputs

1. **Malformed candles produced valid-looking features**
   - NaN or invalid high/low geometry could generate negative wicks, tiny
     substituted ranges, and false pattern matches.
   - Candle inputs now require finite positive prices and valid geometry.

2. **Non-finite volume entered the ledger**
   - NaN volume was accepted by SQLite.
   - Volume must now be finite and nonnegative.

3. **Atomic JSON allowed non-standard numbers**
   - Python emitted `NaN`/`Infinity`, which strict JSON readers reject and
     which can conceal broken calculations.
   - Durable JSON writes now use strict finite JSON.

### Drift statistics

4. **Censored/error rows counted as completed evidence**
   - Any non-null P&L, including `EXPIRED` and `ERROR`, entered drift
     expectancy and win-rate denominators.
   - Only resolved `WIN` and `LOSS` states are used.

5. **Drift configuration and aggregates were weakly validated**
   - Invalid thresholds or non-finite aggregate results could create unstable
     quarantine decisions.
   - Inputs are validated; non-finite completed statistics quarantine.

### Forward-demo acceptance

6. **Reports trusted parsed audit rows without authentication**
   - JSON parsing succeeded even when a record or chain had been edited.
   - Audit verification runs before evidence extraction.

7. **Blocked signals could receive outcomes**
   - A fabricated positive outcome for a blocked decision influenced report
     performance.
   - Such rows are rejected as integrity errors and excluded.

8. **Completion denominator included blocked signals**
   - Outcome completion divided by all signal decisions.
   - It now divides by approved decisions only.

9. **Direct gate configuration bypassed CLI clamping**
   - Invalid sample, drawdown, or concentration values were accepted by direct
     callers.
   - The report function now validates them itself.

## Verification

- 212/212 unit and regression tests passed.
- Python compilation passed.
- New tests cover malformed candles, strict JSON, resolved-only drift,
  threshold validation, blocked-signal outcomes, audit-chain enforcement,
  direct report configuration, and non-finite volume.
- No order-placement code was introduced.

## Remaining risks before enhancements

### Evidence and operations

1. Audit chain locking is still process-local. Multiple OS processes require a
   platform-compatible file lock or a single audit writer.
2. Strict JSON may now surface previously hidden NaN producers. Treat these as
   upstream defects; do not re-enable permissive JSON.
3. Drift monitoring still uses all historical resolved trades. Add frozen
   baseline and recent windows before using it as a degradation alarm.

### Engineering debt

4. Add strict numeric validation to signal and trade writes, not only candle
   records.
5. Validate timestamps and ordering in AI/export snapshots before declaring
   them closed-candle packages.
6. Replace private-lock access in drift monitoring with a ledger query method.
7. Add property-based tests for candle geometry and long/short symmetry.

### Research governance

8. Outcomes must be net of observed costs and traceable to an approved event.
9. Keep blocked decisions in audit counts but never in performance outcomes.
10. Continue broker shadow validation before strategy expansion.

## Recommendation

Use v2.5.8 as the next baseline. Before adding strategies, run strict-JSON soak
tests to identify hidden NaN producers and implement recent-versus-baseline
drift windows.