# v2.5.19 — FVG research boundaries and tracker coverage

Baseline: v2.5.18. Maintenance only; no new strategies or order execution.

- Validate positive integer horizon/sample thresholds even on absent/empty data.
- Require supported timeframe, unique aware chronological indices, finite positive
  OHLC geometry, nonnegative finite volume, complete columns and nonboolean inputs.
- Normalize research indices to UTC without mutating source frames.
- Reject invalid/nonpositive/nonfinite derived entry/stop/target geometry.
- Use resolved WIN/LOSS outcomes for reported expectancy; NO_TOUCH/EXPIRED r is null.
  Add censored counts/resolution rate and explicitly disclose conditional-return basis.
- Include the final formation whose complete forward horizon is present (off-by-one).
- Require entry availability at the touch-bar open before claiming that bar's target
  unless a later bar confirms the target. Otherwise flag entry-bar ordering ambiguity.
  STOP_FIRST remains the conservative policy when both stop and target are present.
- Preserve source research trade-level precision; do not round prices to cents.
- Disclose formation-based horizon, frictionless assumed execution, and non-portfolio
  resolved-sequence drawdown. Session labels use UTC, not displayed timezone.
- Freeze missing-zone countdowns when the timeframe is absent. Only an explicitly
  supplied valid timeframe with no matching zone counts as observed absence.
  Expose observed/unobserved timeframes and current-observed active count.
- Reject evaluation-clock rollback and future zone formation before tracker writes.

Validation: 466/466 tests (26 new); Python/JavaScript and packaged/archive validation
recorded separately. Symmetric BUY/SELL entry-order tests, censoring, geometry,
clock/coverage boundaries and source immutability included. Not Windows/MT5 certified.

Compatibility: ledger schema 3 and tracker schema 2 unchanged. Censored research r
values now null; consumers must not sum them as realized zero returns. Model metrics
can change; old/new reports are not interchangeable. Keep coordinated state backups.

Unresolved: fault injection confirms tracker state can commit before event mirroring
or audit, and retries may emit zero transitions. No tracker transactional outbox was
added in this release. Existing audit-ledger outbox is not proof of tracker evidence
completeness. Enhancements should remain paused; read the detailed audit limitations.
