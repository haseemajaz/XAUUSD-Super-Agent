# Deep Software Audit — v2.5.11

## Outcome

This pass traced opportunity and trade-radar values from candle input through
target selection, reward/risk, ranking, state events, and API output. Twelve
related geometry, state-leakage, malformed-input, and precision issues were
fixed.

## Fixed findings

### Opportunity radar

1. **Breakout targets could be behind entries**
   - A long resistance breakout inherited the support below it, while a short
     support breakdown inherited resistance above it.
   - Structural targets are accepted only on the profitable side; otherwise a
     conservative directional fallback is used.

2. **Absolute reward hid wrong-side targets**
   - Absolute distance could report a strong R:R for a losing target.
   - Reward is now directional and cannot be negative.

3. **Control inputs were unchecked**
   - Negative limits, duplicate timeframes, and invalid current prices had
     ambiguous behavior.
   - These inputs now fail visibly.

4. **Opportunity output discarded precision**
   - Action levels were rounded before downstream consumption.
   - Internal and API-facing values retain source precision.

### Trade radar

5. **Blockers leaked between setups**
   - An EMA candidate could mutate the shared blocker list subsequently used
     by breakout candidates, including the opposite direction.
   - Every candidate now receives an independent blocker list.

6. **Candidate values were trusted**
   - Unknown direction, non-finite values, and invalid readiness could enter
     ranking.
   - Candidate boundary validation is now explicit.

7. **Invalid geometry was not blocked**
   - Wrong-side stops or targets could remain highly graded.
   - Both conditions produce explicit blockers.

8. **Radar R:R used absolute reward**
   - A target behind the trigger appeared profitable.
   - Directional reward returns zero for wrong-side objectives.

9. **Two-decimal IDs could collide**
   - Distinct sub-cent triggers generated the same candidate key.
   - IDs use preserved trigger precision.

10. **Candidate limits were unchecked**
    - Zero, negative, fractional, and boolean limits produced surprising
      slicing.
    - Only positive integers are accepted.

### Candle and state boundaries

11. **Candle matrix trusted frame structure**
    - Naive, duplicate, unordered, non-finite, nonpositive, or impossible
      candles could enter confirmation.
    - Time and OHLC integrity are now validated across the frame.

12. **Rank disappearance implied invalidation**
    - A valid scenario falling outside the published top-N list emitted
      `EXPIRED/INVALIDATED`.
    - It now emits the evidence-accurate `NO_LONGER_RANKED`.

Additional corrections reject unknown candle-gate direction, preserve
lifecycle market-price precision, and reject duplicate required timeframes.

## Verification

- 242/242 unit and regression tests passed.
- Python compilation passed.
- New tests cover directional targets and R:R, blocker isolation, malformed
  candidates, candle-time/OHLC validation, limits, precision, and ranking
  transitions.
- No order-placement code was introduced.

## Remaining risks before enhancements

1. Consolidate the repeated OHLC and finite-number validators.
2. Audit optional analytical packets before trade-radar ingestion rather than
   relying only on their producers.
3. Replace remaining presentation-only two-decimal formatting with
   broker-digit-aware formatting.
4. Convert broad detector exception suppression into rate-limited diagnostics
   without allowing one optional indicator to stop a scan.
5. Add broker/server identity and explicit cutoff metadata to portable exports.
6. Complete MT5 shadow testing across disconnects, DST, rollover, spread
   spikes, and symbol-digit variations.

## Recommendation

Use v2.5.11 as the next maintenance baseline. Keep strategy expansion paused
until the shadow-run checklist confirms that malformed-frame rejection and
directional target gates behave correctly with the live broker feed.