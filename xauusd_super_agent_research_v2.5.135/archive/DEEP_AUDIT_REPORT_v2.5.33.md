# Deep maintenance audit — v2.5.33

## Baseline and scope
This pass checks numerical research reporting, threshold precision, helper/configuration types,
malformed hash-valid metadata and event-summary evidence accounting. Fixtures are synthetic; this is
not a market-data study, profitability evaluation or broker execution test.

The delivered v2.5.32 ZIP was verified: SHA-256
`22b1f5634c1d57aab16a301c378106cfa1d6b17d8bb0a006db95c46e46ec664a`.
ZIP CRC and all 285 payload hashes passed. Unchanged baseline: 986 tests passed in 22.296 seconds.
Work used an isolated v2.5.33 copy; coordinated user histories/bindings were not reset or migrated.

## Concrete reproductions
1. Outcomes [-1.00004,2,2,2] with maximum drawdown 1R returned maximum_drawdown.pass=true,
   actual=1.0. Rounding the result before comparison hid a real threshold breach.
2. Four +0.00001R outcomes returned positive_expectancy.pass=false, actual=0.0. Rounded bootstrap
   endpoints could similarly erase a positive lower bound. Concentration 0.80004 rounded to 0.8000
   before comparison against 0.80, admitting a concentration above the requested ceiling.
3. bootstrap_mean_interval([1e308]*3,samples=10) returned [Infinity,Infinity] despite each input and
   the mathematical mean being finite. Validation float-coerced numeric text but arithmetic still used
   the original string operands. Empty input returned before validating sample/seed settings.
4. wilson_interval(True,True) returned a plausible interval instead of rejecting boolean counts.
   Fractional counts and finite z with overflowing squared-z likewise lacked a strict contract.
5. summarize([NaN TARGET]) returned a successful empty summary with zero expectancy/win rate,
   silently removing the corrupt completed record. Missing resolved outcomes and resolved PnL attached
   to censored reasons also lacked an explicit consistency boundary.
6. Ordinary sums/equity could overflow despite representable final totals/ratios. For [1e308,1e308,
   -1e308], total and drawdown are 1e308 and profit factor is 2; intermediate gross/equity exceeds float
   range. Conversely [1e308,1e308] has an unrepresentable total and must not serialize a successful report.
7. The previous scaled drift mean lost a representable tiny residual after cancellation:
   mean([1e308,1e-320,-1e308]) became 0 although 1e-320/3 is representable.
8. A hash-valid signal record missing rule_version yielded acceptance_status=PASS when other gates
   were configured to pass. UNKNOWN formed a one-element set and passed the frozen-rule condition.
9. A hash-valid list-valued grade raised TypeError: unhashable type: list during histogram aggregation.
   Hash consistency verifies record bytes, not semantic field shapes or authenticated provenance.
10. Direct numeric-text limits passed float-based validation but remained strings for comparisons.
    CLI min-outcomes/drawdown/concentration settings were silently clamped rather than rejected,
    changing the operator's requested policy without an explicit error.

## Corrections
### Decision precision versus display precision
Acceptance now compares the unrounded floating-point expectancy, bootstrap lower endpoint, drawdown
and concentration with normalized limits. Existing rounded overall/group display fields are retained.
acceptance_uses_unrounded_metrics=true identifies the contract; gate actual fields carry the raw decision
values, and maximum_drawdown/regime_concentration gates add numeric limit fields. Inclusivity remains
unchanged: drawdown/concentration <= ceiling, expectancy/CI lower >0.

A displayed expectancy of 0.0000 can therefore coexist with a positive raw gate value. Consumers should
use acceptance_status and acceptance_gates rather than reverse-engineering acceptance from display data.
This removes premature decimal display rounding; it does not promise arbitrary-precision real-number
threshold semantics. Returned metrics and limits are still ordinary finite binary64 values.

### Shared finite arithmetic
research_statistics.py is a small pure reporting helper with no strategy or execution policy. It is
used by demo reporting and event summaries; drift reuses its mean instead of duplicating arithmetic.
Python/NumPy booleans, non-finite and nonnumeric values are rejected; supported numeric text is normalized
before arithmetic. NumPy was already a declared application dependency; no new dependency is added.

Sums/means use math.fsum. When intermediate sum overflow occurs, Decimal.from_float operands are combined
under a high-precision local context; mean division occurs before float conversion. This preserves finite
means of maximum-finite repeated values and representable tiny cancellation residuals. The local context
does not alter global Decimal settings. Final sums/means outside finite reporting range raise ValueError.

Drawdown accumulates exact float operands in a local Decimal context so an intermediate equity peak beyond
float range does not corrupt a representable drawdown. Profit factor uses a common scale for gross gains
and losses; undefined/no-loss profit factor remains null. Unrepresentable ratios or drawdowns are rejected,
not clamped into limits or reported as successful Infinity. The module is for R statistics, not broker cash
accounting, lot-grid execution or certified financial decimal arithmetic.

The demo report catches numerical-statistic failure, records a data_error, sets numerical_statistics_valid
false and returns NOT_READY with null affected aggregate metrics and empty affected breakdowns. Validated
record counts/sign counts remain visible. It never fabricates a zero-valued healthy aggregate from that
failure. Strict JSON serialization is exercised. At normal representable inputs, output rounding and
statistical conventions remain compatible except near numerical/acceptance boundaries corrected here.

### Statistical helpers and configuration
Bootstrap uses normalized float outcomes and finite means for each seeded resample. Sampling count and
seed must be genuine integers, including on empty input; default empty valid input still returns null
endpoints. Local Random(seed) preserves reproducibility and does not mutate global random state. The
existing 2.5%/97.5% order-statistic convention and default 5000 resamples are unchanged. digits=None exposes
raw endpoints for gates; default four-decimal helper display remains.

Wilson wins/total must be genuine nonnegative integers with wins<=total. Boolean/fractional counts and
invalid z/squared-z are refused, as are direct counts outside representable statistical range. The formula
avoids unnecessarily forming total squared; default two-decimal percentage display and zero-sample null
interval remain. Numeric-text z is normalized before use.

Report min_outcomes/seed must be genuine integers; drawdown and concentration limits are normalized finite
numbers in their domains. Booleans cannot become 1/0 thresholds. Invalid configuration is rejected before
reading evidence. CLI arguments are passed unchanged to the same validation boundary; invalid values
produce an argument error/exit 2 and do not write an output file. This deliberately replaces silent clamp
behavior rather than preserving a misleading policy transformation.

### Event summary integrity
Non-finite/bool resolved PnL causes ValueError instead of disappearing from the denominator. None is only
allowed for AMBIGUOUS_SAME_BAR or DATA_END; those reasons must not have resolved PnL. Genuine censored
records remain excluded and counted diagnostically. Existing summary empty-value conventions and legacy
zero-PnL loss-count convention remain; this pass does not redefine trade status/accounting semantics.

Invalid summaries now fail explicitly; caller code must not convert that error into a successful empty
result. Walk-forward and research callers are covered by the full existing regression suite. This is not
an automatic reconciliation/migration of already saved evidence.

### Hash-valid semantic metadata
Missing/blank/case-insensitive UNKNOWN rule versions cannot pass the frozen-rule gate. Malformed non-null
nonstring/blank grade/side values produce data-integrity errors and cannot admit outcomes. Safe histogram
labels prevent list/dict Counter crashes. Optional absent/null grade and side fields remain supported for
legacy records; this does not invent mandatory BUY/SELL or grade eligibility rules for old research logs.

The verified audit chain is still checked first. Shape validation supplements it; neither hash consistency
nor a nonempty rule label authenticates source data, certifies a strategy version or proves complete events.
The default signal-decision-order curve from v2.5.32 is preserved and remains explicitly not realized
trade-close-time cash/account equity.

## Validation and compatibility
44 new regression methods exercise rounding breaches/inclusive thresholds/raw positive values; extreme
finite sums/means/cancellation/drawdown/ratios and overflow refusal; bootstrap determinism/text/configuration;
Wilson count/z boundaries; censored/non-finite summaries; normalized report settings/CLI no-write failures;
strict JSON failure reports; and hash-valid missing/malformed metadata. Tests use real production functions,
SQLite/CSV/audit code where relevant and synthetic inputs. Windows/Tk/MT5 interaction is not available here.

Source, clean staged and ZIP-reconstructed package validation is recorded in VALIDATION_REPORT_v2.5.33.txt.
Database schemas remain web/paper/tracker 4/3/3. Report adds diagnostic/raw-limit fields; consumers should
ignore unknown keys or explicitly update their schema. No new strategy, dependency or order execution.
Upgrade with all launchers stopped, a full coordinated backup, and preserved risk/ownership/audit/history
bindings. Do not delete bad evidence or hand-edit provenance to obtain PASS.

## Remaining work before enhancements
- Intended Windows/Python/Tk/MT5 shadow startup, reconnect, stale data, rollover/DST, spreads, demo fill
  comparison, coordinated shutdown and lot/margin/cost validation. Live MT5 backtesting stays disabled.
- Long scanner/checker/server concurrent soak, forced-kill SQLite WAL/backup/ownership recovery and
  scale benchmarks for full-history drift and bootstrap/report work.
- IID bootstrap/Wilson assumptions are not validated by numerical stability. Serial dependence,
  overlapping signals, regime imbalance, selection/multiple-trial bias and out-of-sample frozen training
  need an empirical study before strategy expansion; no profitability claim is made here.
- Calibration chronology/authentication remains caller-owned. calibration_metrics still filters malformed
  forecast rows; explicit exclusion diagnostics/strict scoring policy deserve a separate follow-up.
- Research OHLC CLI parsing, duplicate-column/timezone provenance, alternate legacy UI/statistical readers
  and all saved export consumers are not certified by this bounded reporting pass.
- Audit-signal-order R drawdown must not be substituted for actual trade-close-time/account equity;
  reconcile real broker fills, costs and outcome times.
- Provider/calendar completeness, macro per-metric publication-vintage and mandatory missing-news policy
  decisions from preceding releases remain. No claim is made that every possible software bug is removed.
