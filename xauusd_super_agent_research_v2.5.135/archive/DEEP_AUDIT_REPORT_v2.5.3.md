# Deep Software Audit — v2.5.3

## Outcome

This audit targeted hidden historical contamination and stale detector output
before further strategy work. Eleven related correctness and integrity issues
were fixed. The most important finding was that several live-style detectors
did not preserve “as-of” time when called by the historical scanner.

## Fixed findings

### Critical detector integrity

1. **Historical candle matches became current signals**
   - The candle detector scanned every bar, then rebuilt old matches with the
     latest entry price and timestamp.
   - It now evaluates only the latest closed bar.

2. **Wall-clock contamination in backtests**
   - Session, killzone, weekday, composite score and Asian-fade logic used
     `datetime.now()`.
   - Historical scans therefore changed according to when the test ran.
   - All time-sensitive decisions now use the last evaluation-bar timestamp.

3. **Cross-day session ranges**
   - Hour filters pooled every Asian or London bar in the loaded history.
   - Ranges now use one explicit UTC session associated with the evaluation
     bar.

4. **Biased Asian-range approximation**
   - Asian Range Fade selected the ten smallest recent candles, even when they
     came from unrelated sessions.
   - It now uses actual UTC Asian-session bars.

### Historical evidence and confidence

5. **Fabricated sparse win rate**
   - Fewer than three completed examples were returned as a 50% win rate and
     could boost confidence.
   - Sparse evidence is now unsupported, receives no boost and discloses its
     completed support.

6. **Current ATR leaked into old simulated trades**
   - Embedded historical checks built every old stop with the latest ATR.
   - ATR is now calculated using only information available at each historical
     bar.

7. **Momentum counts were reversed**
   - Bearish exhaustion displayed the bear count as prior bullish candles and
     vice versa; the strong-run bonus used the same wrong variable.
   - Names, notes and bonuses now use the correct prior-direction count.

8. **Directional percentages were incomplete**
   - An unexplained extra denominator point caused bull and bear percentages
     not to total 100.
   - Scores are normalized directly and the second side is the complement.

### Persistence and resolution

9. **Bar data suppressed valid tick fallback**
   - Any valid MT5 frame caused an unconditional continue, even when no stop or
     target was reached.
   - Unresolved rows now continue into executable bid/ask tick resolution.

10. **Invalid setups could enter the database**
    - Persistence accepted non-finite values, invalid directions and reversed
      stop/target geometry.
    - Setup payloads now have explicit numeric and directional validation.

11. **Invalid ticks could enter the database**
    - Direct callers could store non-finite, negative or crossed quotes.
    - Tick persistence now rejects them.

## Verification

- 171/171 unit and regression tests passed.
- Python compilation passed.
- Eight new tests cover stale candle emission, historical bar time, isolated
  session ranges, bar-to-tick fallback, persistence validation, sparse
  evidence, as-of ATR and momentum-count correctness.
- No order-placement code was introduced.

## Remaining risks before enhancements

### Target-environment validation

1. Run the full scanner on Windows with the intended MT5 broker and capture
   quote, bar and symbol-spec snapshots.
2. Replay a frozen set of decisions through bar, tick and demo-fill paths and
   compare every disagreement.
3. Validate daylight-saving expectations. The code intentionally defines
   windows in UTC; broker/server labels may use another timezone.

### Engineering debt

4. Split `patterns.py` into detector families with shared validated inputs.
5. Replace remaining optional-indicator broad exceptions with typed errors and
   per-detector health counters.
6. Consolidate time/session utilities across scanner, signal filter, ledger
   and research engines.
7. Add property-based tests for OHLC geometry, timezone boundaries and
   long/short symmetry.

### Research governance

8. Rename the legacy “Win Probability” display to “Directional Score” unless
   it is calibrated prospectively; its current arithmetic score is not an
   empirical probability.
9. Increase embedded detector evidence gates beyond three observations before
   allowing promotion. Three is only a guard against fabricated support, not
   a statistically useful sample.
10. Freeze variant counts, data windows and rejection criteria before adding
    new logic to avoid repeated-testing bias.
11. Continue separating software correctness from profitability claims.

## Recommendation

Use v2.5.3 as the next engineering baseline. Before adding strategies, complete
broker-specific shadow validation and decide whether the legacy composite
“probability” output should be removed or replaced by calibrated out-of-sample
probabilities.