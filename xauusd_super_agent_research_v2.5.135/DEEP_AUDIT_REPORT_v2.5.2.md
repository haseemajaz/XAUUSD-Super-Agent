# Deep Software Audit — v2.5.2

## Outcome

This audit reviewed the legacy backtest, database outcome resolver, volume
detectors, confluence language and public sizing/quote APIs before additional
strategy enhancements. Fourteen concrete defects or misleading behaviors were
corrected. The build remains research and paper-trading software and does not
place orders.

## Fixed findings

### High-impact research correctness

1. **Expired observations polluted performance**
   - Legacy analytics included horizon-expired records and their mark-to-market
     P&L in win rate, expectancy, drawdown and per-strategy results.
   - Expiry is now treated as censored. Both total records and completed trades
     are reported.

2. **Permanent deduplication removed recurring trades**
   - A name/direction/price key was retained for the whole history.
   - Deduplication now expires after the forward horizon.

3. **Holding duration was off by one**
   - A stop or target on the first simulated bar reported zero bars held.
   - Exit bars are now counted inclusively.

4. **Regime detection depended on absolute price units**
   - `ATR > 60` could force volatility classification on one broker scale while
     producing another classification on an equivalent scale.
   - Classification now uses relative volatility and validates the OHLC input.

5. **Undefined profit factor was fabricated**
   - No-loss samples divided gross profit by `0.01`, creating an extreme but
     apparently valid statistic.
   - Profit factor is now `null` when gross loss is zero.

### Outcome resolution and market mechanics

6. **Mid-price determined live outcomes**
   - Stored bid/ask existed, but the resolver selected the mid price.
   - BUY exits now use bid and SELL exits use ask.

7. **Boundary excursions were omitted**
   - Resolution checked stop/target before updating MFE/MAE.
   - Excursions now include the resolving bar or tick.

8. **Tick duration used batch length**
   - `bars_to_exit` recorded all fetched ticks even when exit occurred earlier.
   - It now records the one-based position of the resolving tick.

9. **Resolver errors were silent**
   - MT5-bar failures disappeared into a broad exception.
   - A rate-limited warning is emitted before fallback.

### Hidden signal and runtime defects

10. **VWAP signals were silently disabled**
    - A malformed Series-to-float conversion raised before the valid VWAP
      expression and was swallowed.
    - The invalid expression was removed and output is regression-tested.

11. **Offline helper imports were coupled to MT5**
    - Failure to import MetaTrader 5 also prevented pattern enums/helpers from
      being defined in `backtest.py`.
    - Pattern imports are independent; only the MT5 runner is optional.

12. **Confluence copy bypassed risk governance**
    - High scores instructed the user to take a trade at full size.
    - Output now requests risk-gate review and remains advisory.

13. **Quote precision was erased**
    - Bid, ask and spread were rounded to two decimals in shared API state.
    - Broker-native float precision is preserved.

14. **Generic sizing looked broker-authoritative**
    - User-supplied pip assumptions produced an `approved` result without
      identifying the estimate model.
    - The response now labels the generic model and requires broker contract,
      tick-value, conversion and volume-limit verification.

## Verification

- 163/163 unit and regression tests passed.
- Python compilation passed for the package.
- Added regression coverage for every high-impact finding above.
- No automatic order submission path was introduced.

## Residual risks before strategy expansion

### Must validate in the target environment

1. Run Windows + MetaTrader 5 integration tests on the intended broker.
2. Compare frozen signals across bar simulation, bid/ask tick replay and demo
   fills, including spread spikes and same-tick ambiguity.
3. Validate symbol digits, contract size, tick value, conversion currency,
   stops level, freeze level, volume step and volume limit from live broker
   metadata.
4. Exercise reconnect, stale-tick, crossed-quote and partial-history behavior.

### Engineering debt

5. Split `patterns.py` and `server.py` into smaller tested modules; their broad
   exception surfaces remain the largest maintainability risk.
6. Replace remaining optional-indicator `except Exception` handlers with typed
   failures plus health counters.
7. Consolidate the legacy backtest and newer event/tick backtest semantics so
   censoring, costs and fill policy have one implementation.
8. Add route-level tests for malformed JSON/query inputs and concurrent
   scanner/backtest/database activity.

### Research quality

9. Estimate slippage and spread distributions by session and event state from
   prospective broker data.
10. Freeze a prospective evaluation protocol before adding new strategies:
    data window, variants attempted, selection rule and rejection criteria.
11. Require minimum sample size, uncertainty intervals and transaction-cost
    sensitivity for every promoted strategy/timeframe.
12. Keep profitability claims separate from software correctness; passing this
    audit does not establish edge or future returns.

## Recommendation

Use v2.5.2 as the engineering baseline. Begin strategy enhancements only after
the target-broker integration and frozen-signal shadow comparison complete.