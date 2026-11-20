# Deep Software Audit — v2.5.1

## Outcome

The pre-enhancement audit found and corrected fourteen concrete correctness,
data-integrity and observability issues. No automatic execution path was added.
The software is suitable for continued research and shadow testing, subject to
the environment limitations below.

## Fixed findings

### Critical research/accounting

1. **Censored win-rate denominator**
   - Completed wins were divided by every record, including `DATA_END` and
     ambiguous censored records.
   - Fixed to use completed finite outcomes only.

2. **Probability metric mismatch**
   - Walk-forward calibration metrics scored the conservative lower-bound
     probability instead of the point forecast.
   - Trades now retain point probability, lower bound, decision probability,
     calibration scope and sample count separately.

3. **Prior-only signal release**
   - An empty or tiny training sample could produce a smoothed 50% prior that
     passed a 50% minimum threshold.
   - Hierarchical calibration now exposes support count, and the backtester
     requires the configured minimum before releasing a calibrated signal.

4. **Boolean parsing**
   - Python treats the non-empty string `"False"` as true.
   - Calibration now accepts only booleans or numeric 0/1 outcomes.

### Execution and risk

5. **Invalid target slippage**
   - Tick replay reduced a long take-profit fill below its sell-limit price
     and increased a short target above its buy-limit price.
   - Target fills now respect the limit; stop and time exits retain adverse
     slippage.

6. **Broker stop-distance reference**
   - Minimum stop/target distance was measured from the mid-price signal.
   - It is now measured from estimated executable ask/bid entry.

7. **Final excursion loss**
   - MFE/MAE calculated on the closing tick was not written to the ledger.
   - Closing updates now persist final excursion values.

### Data and time integrity

8. **Unchecked OHLC**
   - Direct event-backtest callers could supply naive timestamps, NaN,
     nonpositive prices or invalid high/low geometry.
   - These inputs now fail before signal evaluation.

9. **Silent spread fallback**
   - A malformed requested spread column silently fell back to a constant.
   - The run now fails with the exact row and column.

10. **Stale feed health**
    - Health monitoring recorded scanner polling time rather than broker tick
      time, so a repeated old quote could appear healthy.
    - It now uses the observed tick timestamp and detects future timestamps.

11. **Timezone stripping**
    - Mixed aware/naive signal timestamps were compared after removing timezone
      data.
    - Both are normalized to UTC; naive values follow the project's explicit
      UTC convention.

12. **MT5 quote validation**
    - Symbol resolution and tick reads could accept crossed, non-finite or
      timestamp-less quotes.
    - These now fail and trigger the existing reconnect/health path.

### Operational visibility and API validation

13. **Silent database degradation**
    - One live server scanner path swallowed all database persistence errors.
    - It now emits a rate-limited operational warning.

14. **Unchecked public helper inputs**
    - Invalid fold sizes, calibration edges/priors, reliability-bin count,
      news windows, Wilson counts and bootstrap sample counts could produce
      misleading output or runtime errors.
    - All now have explicit validation and deterministic failure messages.

## Verification

- 152/152 unit and regression tests passed.
- Python compilation and AST parsing passed.
- Five embedded JavaScript bundles passed syntax checks.
- No `order_send()` or equivalent automatic execution call exists.
- Package and per-file checksum validation passed.

## Remaining risks before larger enhancements

### High priority

1. Validate Windows + MetaTrader 5 behavior on the intended broker, including
   stale ticks, crossed/zero quotes, stop levels, volume limits and history
   completeness.
2. Compare bar outcomes, tick replay and actual demo fills under the same
   frozen signal set.
3. Add empirical slippage distributions by session, event state and spread
   percentile.

### Engineering debt

4. Split `patterns.py` and `server.py` behind characterization tests. Their
   size and broad exception surfaces remain the largest maintainability risk.
5. Centralize session classification shared by the scanner, ledger,
   opportunity radar and portfolio guard.
6. Convert remaining noncritical broad exception handlers into typed failures
   or rate-limited degraded-state warnings.
7. Add Windows integration tests for Flask routes, MT5 reconnect and shutdown.

### Research governance

8. Replace all-history drift checks with preregistered recent and baseline
   windows so old results cannot mask current degradation.
9. Track the complete research trial registry; multiplicity adjustment is only
   valid when abandoned variants are counted.
10. Require prospective broker-specific evidence before changing the
    research-only boundary.

## Recommendation

Use v2.5.1 as the stable baseline for the next enhancement cycle. Do not add
new strategy complexity until Windows/MT5 integration and shadow tick/fill
comparisons pass. Engineering validation still does not establish
profitability.