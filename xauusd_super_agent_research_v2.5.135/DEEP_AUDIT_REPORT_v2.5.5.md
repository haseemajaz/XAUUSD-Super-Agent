# Deep Software Audit — v2.5.5

## Outcome

This pass audited the boundaries where research inputs become calibration,
walk-forward decisions, persisted snapshots, and broker-aware plans. Twelve
related validation and integrity failures were corrected before strategy
enhancement work.

## Fixed findings

### Calibration and support

1. **NaN prediction selected a real calibration bin**
   - Non-finite confidence failed every comparison and fell back to the first
     bin.
   - Non-finite prediction input now fails explicitly.

2. **Out-of-range fit rows inflated apparent support**
   - Confidence outside all edges contributed to row/sample counts but not to
     any bin.
   - Fit now rejects values outside the configured edge range.

3. **Calibration thresholds accepted malformed values**
   - Fractional, boolean, or invalid sample floors could be truncated.
   - Interval and hierarchical support parameters are now strictly validated.

### Data and artifact integrity

4. **Non-finite OHLC passed quality checks**
   - Comparisons against NaN are false, so affected rows were not counted as
     nonpositive or invalid geometry.
   - Non-finite rows now have a dedicated count and block usability.

5. **Empty datasets appeared usable**
   - A zero-row quality report had no failures.
   - Empty data now fails `assert_usable`.

6. **Snapshot manifests were trusted too broadly**
   - Schema/timeframe mismatches were not checked and a manifest filename
     could escape the snapshot directory.
   - Schema, timeframe, and local-basename constraints are enforced.

### Research configuration

7. **Fold parameters were converted but not normalized**
   - Validation called `int()` but later arithmetic still used the original
     fractional/string values.
   - Fold sizes and steps now require actual integers.

8. **Invalid candidate grids could enter selection**
   - NaN, duplicate, or out-of-range confidence candidates were accepted.
   - Candidate values must be unique finite percentages.

9. **Zero declared trials silently changed meaning**
   - `declared_trials=0` fell through to candidate count because of truthiness.
   - A supplied invalid trial count now fails.

10. **Event configuration had numeric gaps**
    - Fractional bar counts and NaN confidence/probability settings could
      survive validation and fail later or change comparisons.
    - Integer, finite, positivity, and range rules are explicit.

### Broker-aware risk

11. **Auxiliary broker fields could bypass limits**
    - NaN point or stop-level values made minimum-distance comparisons false.
    - Point, stops level, and volume limit are validated.

12. **Spread could invert executable geometry**
    - Signal-level geometry could be valid while estimated ask/bid entry moved
      beyond the target.
    - The plan now blocks unless executable entry remains between stop and
      target.

## Verification

- 188/188 unit and regression tests passed.
- Python compilation passed.
- Nine new tests cover calibration bounds, non-finite data, empty data,
  manifest safety, fold/candidate validation, event configuration, risk
  configuration, broker fields, and executable geometry.
- No order-placement code was introduced.

## Remaining risks before enhancements

### Broker and integration

1. Validate snapshot and symbol-spec behavior against the intended Windows/MT5
   installation.
2. Query current directional exposure before treating broker `volume_limit` as
   remaining capacity.
3. Compare estimated executable entry with recorded demo ask/bid at decision
   time.

### Engineering debt

4. Remove the legacy cross-timeframe `adjust_sl_tp` helper or make its required
   ATR timeframe explicit.
5. Validate and cryptographically bind manifest metadata as well as CSV bytes
   when snapshots become exchangeable artifacts.
6. Replace remaining broad optional-detector exceptions with typed errors and
   health counters.
7. Consolidate validation helpers to reduce drift between backtest, tick
   replay, database, and risk modules.

### Research governance

8. Require enough completed calibration outcomes per selected bin, not only at
   global/model scope.
9. Register every attempted threshold and strategy variant for multiplicity
   control.
10. Keep the software-correctness audit separate from any profitability claim.

## Recommendation

Use v2.5.5 as the next baseline. Prioritize broker integration, shadow replay,
and calibration-support review before adding new strategy logic.