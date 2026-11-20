# Deep Software Audit — v2.5.4

## Outcome

This audit focused on the path from detector output through filtering, trade
qualification, broker-level geometry, and historical execution. Ten related
defects or misleading behaviors were corrected before adding strategy
complexity.

## Fixed findings

### High-impact trade-level integrity

1. **Cross-timeframe ATR overwrote structural levels**
   - The filter calculated regime ATR from H1 and used it to rebuild every
     M1/M5/M15 stop and target.
   - Structural detector levels are now preserved for broker-aware validation.

2. **Event targets violated limit-price semantics**
   - Exit spread and slippage could push a long target below its sell limit or
     a short target above its buy limit.
   - Target fills are now clamped to legal limit-or-better prices. Entry costs
     and market-stop slippage remain represented.

3. **Invalid geometry still reported positive R:R**
   - Absolute distances produced a plausible ratio even when stop and target
     were on the wrong sides.
   - R:R is now zero for wrong-side and neutral geometry.

### Scoring and qualification

4. **A heuristic was labelled probability**
   - The legacy composite arithmetic score had no out-of-sample calibration
     but was displayed as `Win Probability`.
   - It is now `Directional Score`; calibrated probability remains confined to
     the calibration/trade-logic path.

5. **Invalid transaction-cost inputs were neutralized**
   - NaN or negative slippage could be clamped into a zero-cost calculation.
   - Spread, slippage, and ATR must now be finite and nonnegative or the trade
     is blocked.

6. **Malformed calibration support was unsafe**
   - NaN or non-integral support could raise during conversion or bypass a
     clear diagnostic.
   - Support is validated as a nonnegative integer and malformed values block.

### Deduplication and time

7. **Configured deduplication duration was ignored**
   - The class stored `window_minutes` but always created 15-minute buckets.
   - Buckets now use the configured duration.

8. **Deduplication mixed timezone forms**
   - Naive and aware times could produce incompatible keys and cleanup
     comparisons.
   - Evaluation times are normalized to UTC.

### API and replay boundaries

9. **Mid-price precision remained truncated**
   - Bid, ask, and spread had been fixed previously, but shared mid-price state
     still rounded to two decimals.
   - Native float precision is now retained throughout the API state.

10. **Reversed tick horizons looked like missing data**
    - An exit cutoff before entry returned an empty/censored observation.
    - It now fails validation explicitly.

## Verification

- 179/179 unit and regression tests passed.
- Python compilation passed.
- New tests cover legal target fills for both directions, structural-level
  preservation, configurable deduplication, timezone normalization, geometry,
  invalid costs, invalid calibration support, score labelling, and replay
  horizons.
- No order-placement code was introduced.

## Remaining risks before enhancements

### Target environment

1. Validate preserved detector levels against the intended broker tick grid,
   stop level, freeze level, and executable entry.
2. Compare bar target fills with real/demo limit execution, including positive
   price improvement and partial liquidity.
3. Confirm broker-reported `volume_limit` against existing directional
   exposure; the current advisory planner does not query open exposure.

### Engineering debt

4. Remove or quarantine the legacy `adjust_sl_tp` helper so future callers do
   not reintroduce cross-timeframe ATR overwrites.
5. Add one shared validated market-data object for patterns, filtering,
   backtesting, and server state.
6. Replace residual execution-like prose in detector notes with consistent
   research-only language.
7. Add route-level fuzz tests for non-finite query parameters and malformed
   scanner state.

### Research governance

8. Do not treat `Directional Score` or detector confidence as probability.
9. Require prospective out-of-sample calibration support for expected-value
   decisions.
10. Freeze broker, cost, window, variant, and acceptance assumptions before
    strategy enhancements.

## Recommendation

Use v2.5.4 as the next baseline. The next work should be integration and shadow
validation—not additional indicators—until structural levels and legal fill
semantics match demo execution on the intended broker.