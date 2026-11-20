# Deep Software Audit — v2.5.10

## Outcome

This pass reviewed the pre-trade context boundary and traced the earlier
export-precision fix backward through live signal construction. Twelve related
fail-open, malformed-data, and precision defects were fixed.

## Fixed findings

### Release-readiness boundary

1. **Invalid costs could pass**
   - Negative or non-finite spread and zero/invalid ATR produced a ratio of
     zero.
   - Invalid cost inputs now block, and an undefined ratio is reported as null.

2. **Missing context was permissive**
   - Empty session, volatility, or MTF dictionaries passed their gates.
   - Each evidence family must now have a recognized state.

3. **No MTF evidence looked mixed**
   - Zero available frames returned `MIXED`.
   - It now returns `UNKNOWN` and cannot satisfy readiness.

4. **Invalid direction implied short**
   - Every value other than `LONG` was treated as short.
   - Only `LONG` and `SHORT` are accepted.

5. **Context frames trusted malformed prices**
   - Missing, non-numeric, non-finite, nonpositive, or impossible OHLC could
     produce neutral-looking context.
   - Eligible frames now fail visibly on corrupt price data.

### Gold intelligence

6. **Freshness configuration was unchecked**
   - Negative, zero, NaN, or infinite age limits had undefined semantics.
   - Freshness must be positive and finite.

7. **Macro domains were unchecked**
   - Impossible percentiles, negative ratios, and correlations outside
     [-1, 1] could influence warnings or scores.
   - CSV loading sanitizes these to missing, while direct contexts are strict.

8. **Technical closes accepted corrupt values**
   - NaN or nonpositive closes could degrade into neutral evidence.
   - Technical inputs now require finite positive numeric closes.

### Trade-level precision

9. **Primary detectors rounded at construction**
   - Entry, stop, and target values were forced to two decimals before later
     validation or export.
   - Pattern constructors now retain source precision.

10. **Playbook and experimental detectors repeated the defect**
    - Both paths independently rounded all trade levels.
    - They now retain native float precision.

11. **Dynamic ATR levels were rounded early**
    - Regime-adjusted stops and targets lost broker/source precision.
    - Calculation precision is preserved; presentation may format separately.

12. **Live API rounded again**
    - Scanner state serialized entry, stop, and target to two decimals.
    - The API now exposes the preserved values.

## Verification

- 231/231 unit and regression tests passed.
- Python compilation passed.
- New tests cover invalid market costs, unavailable evidence, malformed OHLC,
  invalid MTF direction, invalid gold domains/freshness, corrupt technical
  closes, and end-to-end signal-level precision.
- No order-placement code was introduced.

## Remaining risks before enhancements

1. Centralize repeated frame and numeric validation across analytical modules.
2. Make user-interface price formatting broker-digit-aware while keeping
   internal values unrounded.
3. Add broker/server identity and an explicit data cutoff to portable exports.
4. Add recent-versus-baseline drift windows and migration backups.
5. Complete an MT5 demo/shadow run across DST, rollover, spread spikes, and
   disconnect/reconnect scenarios.
6. Treat new strategy logic as experimental until walk-forward, calibration,
   cost sensitivity, and forward-demo gates pass.

## Recommendation

Use v2.5.10 as the maintenance baseline. Do not begin strategy expansion until
the broker shadow-run checklist passes and context-unavailable cases are
confirmed to remain fail-closed in live operation.