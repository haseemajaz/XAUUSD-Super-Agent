> **Quote integrity revision:** Live quote geometry is checked more strictly; custom producers should supply consistent unrounded bid, ask, midpoint and spread. See `../QUOTE_PUBLICATION_INTEGRITY_REPORT.md`.

> **Chart-studio study revision:** The trend summary requires at least 50 loaded candles and indicator methods and scale limitations are clearer. This does not change scanner calculations. See `../TERMINAL_STUDY_CONFIDENCE_REPORT.md`.

> **Host access revision:** Desktop pages and read APIs now allow loopback Host authorities by default. Custom addresses need `XAUUSD_ALLOWED_HOSTS`; this does not authenticate readers. See `../HOST_ACCESS_SECURITY_REPORT.md` for exact matching, compatibility and remote-access limitations.

# Current setup and revision guide

See [START_HERE_SESSION_CONSISTENCY.md](START_HERE_SESSION_CONSISTENCY.md) for the latest changes, then follow the v2.5.135 setup guide.

---

# Current setup and revision guide

See [START_HERE_SESSION_INTEGRITY.md](START_HERE_SESSION_INTEGRITY.md) for the latest changes, then follow the v2.5.135 setup guide.

---

> **Latest revision:** Read [START_HERE_ALLIGATOR_CONTEXT.md](START_HERE_ALLIGATOR_CONTEXT.md) for the latest setup guidance.

> **Current revision:** Read [START_HERE_CONTEXT_EVIDENCE.md](START_HERE_CONTEXT_EVIDENCE.md) first for the neutral-session correction, evidence display and limitations.

**Latest complete bundle:** see `START_HERE_SESSION_FILTER.md` for the current setup-filter revision and setup.

**Previous bundle revision:** see `START_HERE_CHECKLIST.md` for the current checklist revision, setup and important limitations.

**Previous bundle revision:** see `START_HERE_MARKET_SNAPSHOT.md` for the current market-snapshot revision and setup.

**Previous bundle revision:** see `START_HERE_LEGACY_ACCOUNT.md` for legacy account-currency and freshness changes.

**Earlier bundle revision:** see `START_HERE_ACCOUNT_CURRENCY.md` for the main web dashboard’s account-currency correction and remaining legacy-interface limitation.

**Current complete bundle:** see `START_HERE_DESKTOP_HISTORY.md` for this bundle’s desktop session-history enhancement and `START_HERE_v2.5.147.md` for setup.

## Current delivery — v2.5.147

Open [START_HERE_v2.5.147.md](START_HERE_v2.5.147.md) for the complete app, setup and validation limits. Earlier release guides, checksums and audits are historical. Execution remains disabled.

---

## Browser (Playwright) suites

The 47 Playwright suites (37 desktop `tests/browser_*.cjs`, 10 browser
edition `browser_edition/tests/browser*.cjs`) have one documented command.
From the package root (the folder containing this project and
`browser_edition/`):

    npm install                 # pinned playwright 1.49.1 (package.json)
    npx playwright install chromium   # downloads Chromium — needs approval
    npm run test:browser        # tools/run_playwright_suites.cjs

The runner starts the browser edition server on 127.0.0.1:8766 itself,
honours `CHROMIUM_PATH`, and reports suites that need historical
positional arguments as SKIPPED-ARGS instead of failing them.
**Status in v2.5.147: set up but NOT run** — the Chromium download
was not attempted under this release (recipe copy-instruction
fix + per-instance MT5 terminal selection scope only);
across previous releases the runtime approval card timed out six
times, so these suites remain a manual gate alongside
`WINDOWS_MT5_SMOKE.md`. To run them locally:
approve the download prompt when it appears, or run the three
commands above on your own machine.

## Vendored assets & charting

Chart.js 4.4.1 is vendored exactly once, at `static/vendor/chart.umd.js`;
the browser edition references the same build (the release builder injects
it into `browser_edition/` at package time — see `browser_edition/VENDOR.md`).
The desktop terminal (`xau_terminal.html`) deliberately does **not** use
Chart.js: its hand-drawn canvas chart is a design decision (custom
crosshair/overlay rendering with no library dependency), not an omission.

## Previous delivery — v2.5.134 (historical)

Open [START_HERE_v2.5.134.md](START_HERE_v2.5.134.md) for the merged complete app, setup, verification and limits. Earlier guides, manifests and validation records are historical. Execution remains disabled.

---

## Previous delivery — v2.5.133 (historical)

For setup, safety limits and release notes, open [START_HERE_v2.5.133.md](START_HERE_v2.5.133.md). This complete source-based app is for research; execution remains disabled.

---

## Previous delivery — v2.5.132 (historical)

For setup, safety limits and release notes, open [START_HERE_v2.5.132.md](START_HERE_v2.5.132.md). This complete source-based research app does not enable execution.

---

# XAUUSD Super Agent — Research Edition

This is a cleaned, merged **signal-scanning and paper-trading research build**.
It does **not** place orders.

## Previous delivery — v2.5.131 (historical)

Start with [START_HERE_v2.5.131.md](START_HERE_v2.5.131.md). This complete source-based build improves Research signals display and selection accuracy. Execution remains disabled.

## Historical delivery — v2.5.130

Start with [START_HERE_v2.5.130.md](START_HERE_v2.5.130.md). This complete source-based build improves Active selection navigation and keeps selected details current. Execution remains disabled.

## Historical delivery — v2.5.129

Start with [START_HERE_v2.5.129.md](START_HERE_v2.5.129.md). This complete source-based build includes the updated Active observations panel. Execution remains disabled.

## Historical delivery — v2.5.128

Start with [START_HERE_v2.5.128.md](START_HERE_v2.5.128.md) for full contents, Windows prerequisites, launch/upgrade steps and research-alert controls. This is the complete source-based app, not a patch or standalone installer. Read [CHANGELOG_v2.5.128.md](CHANGELOG_v2.5.128.md) and [DEEP_AUDIT_REPORT_v2.5.128.md](DEEP_AUDIT_REPORT_v2.5.128.md) for changes and tested limits. Execution remains disabled.

Older release notes below and earlier manifests/evidence are historical.

## v2.5.86 Overlapping-warning and audit-reader recovery

Preserves every active warning reservation when shorter/zero-interval calls overlap and
fail; normalizes deep audit JSON parser failures so reports return a warning rather than
crash. Audit appends still refuse unreadable evidence; hashes and stored files are not rewritten.

24 new regression/control methods; 3,139 total tests. All 4,172 prior cases remain unchanged;
264 recovery cases match independent contracts. See CHANGELOG_v2.5.86.md,
DEEP_AUDIT_REPORT_v2.5.86.md and VALIDATION_REPORT_v2.5.86.txt. No enhancement, dependency,
strategy, risk-setting, schema, live-order or historical-file change. Back up and extract fresh.
Authentic broker replay and native Windows/MT5 shadow acceptance remain open gates;
enhancements remain paused. Logging-call success does not attest physical delivery.

## v2.5.85 Warning recovery and saved-state guards

Validates warning intervals/keys before side effects, preserves retry availability after
raised logging failures, and quarantines deeply nested unreadable risk state without
rewriting files or resetting anchors. Zero warning intervals remain valid. Logging-call
success is not proof of physical delivery.

34 new regression/control methods; 3,115 total tests. All 4,005 prior comparisons remain
unchanged; 167 diagnostic/state cases match the corrected reference. See CHANGELOG_v2.5.85.md,
DEEP_AUDIT_REPORT_v2.5.85.md and VALIDATION_REPORT_v2.5.85.txt. No enhancement, dependency,
strategy, risk-setting, schema, live-order or stored-history change. Back up and extract fresh.
Authentic broker replay and native Windows/MT5 shadow acceptance remain open gates;
further enhancements remain paused.

## v2.5.84 Advisory sizing range corrections

Recovers finite budgets,per-lot risk,capped volume and percentages lost through intermediate
under/overflow. Exact native-operand fallbacks run only when the existing calculation loses
its positive finite range; ordinary calculations and decimal lot-grid policy remain unchanged.
True final unreportable values,invalid inputs and risk/broker guards still block.

35 new regression/control methods;3,081 total tests. All3,717 prior comparisons are unchanged;
another288 sizing cases match an independent Decimal oracle. See CHANGELOG_v2.5.84.md,
DEEP_AUDIT_REPORT_v2.5.84.md and VALIDATION_REPORT_v2.5.84.txt. No enhancement,dependency,
strategy/risk-setting,schema,live-order or stored-history change. Back up data and extract fresh.
Authentic broker replay and native Windows/MT5 shadow acceptance remain open gates before
enhancements. Recovered advisory plans are manual/paper-only,not broker execution approval.

## v2.5.83 Runtime and historical-evidence validation

Closes scanner equity and history scalar type-erasure gaps before durable state changes;
uses the existing exact midpoint helper in publication and broker-history checks; rejects
falsy malformed live account contexts. Valid numeric adapters, optional missing account
context, freshness/geometry tolerances and risk policies remain unchanged.

39 new regression/control methods; 3,046 total tests. All 3,169 prior comparisons remain
identical; another 548 downstream boundary scenarios verify state preservation, oracle
midpoints and intentional corrections. See CHANGELOG_v2.5.83.md, DEEP_AUDIT_REPORT_v2.5.83.md
and VALIDATION_REPORT_v2.5.83.txt. No enhancement, dependency, strategy, risk limit, live
execution, schema or history migration change. Back up runtime data and extract fresh.
Authentic broker replay and native Windows/MT5 shadow acceptance remain open gates before
enhancements. Existing stored evidence is not automatically rewritten.

## v2.5.82 Native data validation and cooldown corrections

Closes native quote/account type-erasure gaps before float conversion, corrects native
midpoint rounding using the existing exact-operand helper, and rejects malformed or
overflowing alert cooldowns. Native text/Decimal quote/account fields are intentionally
rejected; legitimate signed account values, alert configuration adapters and separate
checker adapters remain supported. Some final-bit midpoints intentionally change.

57 new regression/control methods; 3,007 total tests. All 2,041 frozen comparisons remain
identical (one expected refusal). Another 1,128 native/alert cases cover independent
midpoint arithmetic and the intentional boundary changes. See CHANGELOG_v2.5.82.md,
DEEP_AUDIT_REPORT_v2.5.82.md and VALIDATION_REPORT_v2.5.82.txt. No enhancement, dependency,
strategy, live execution, schema or history migration change. Back up runtime data and
extract fresh. Authentic broker replay and native Windows/MT5 shadow acceptance remain
open gates; keep enhancements paused until target-environment acceptance completes.

## v2.5.81 Exact portfolio risk arithmetic

Preserves native operands through weighted P&L aggregation and exposure comparisons.
Recoverable intermediate under/overflow no longer hides losses or finite residuals;
unreportable nonzero final aggregates fail closed. Diagnostics stay rounded floats,
while admission uses exact native operands. Boundary decisions can intentionally differ
(e.g. native 0.9+0.1 exceeds 1.0); this is not a decimal-currency reinterpretation.

40 new regression/control methods; 2,950 total tests. See CHANGELOG_v2.5.81.md,
DEEP_AUDIT_REPORT_v2.5.81.md and VALIDATION_REPORT_v2.5.81.txt. All 1,689 prior comparisons
remain identical (one expected refusal); 352 additional ledger cases match an independent
Decimal oracle, with all source evidence unchanged. No enhancement, dependency, risk-limit
setting, strategy, live execution or migration change. Back up runtime data and extract
fresh; real broker replay and native Windows/MT5 shadow acceptance remain open gates.

## v2.5.80 Calendar validation and broker integer fidelity

Rejects lossy complex/array calendar settings, preserves exact native integer broker
constraints, rejects fractional constraints and negative values hidden by underflow,
and returns guarded validation failures for oversized plan/broker/rounding inputs.
No news-window policy, strategy, sizing formula, dependency, live execution or state
migration changes. 40 new regression/control methods; 2,910 total tests.

See CHANGELOG_v2.5.80.md, DEEP_AUDIT_REPORT_v2.5.80.md and
VALIDATION_REPORT_v2.5.80.txt. All 857 prior comparisons remain identical (one expected
range refusal), as do 832 additional calendar cases. Independent matrices cover 1,752
broker and 63 calendar scalar cases. Back up runtime data and extract fresh. Real
broker replay and native Windows/MT5 shadow acceptance remain open gates; passing
these checks is not whole-software bug-free, security or profitability proof.

## v2.5.79 Health and risk validation boundaries

Corrects false/empty tick timestamp fallback, unsafe health-duration coercion,
analogous risk/portfolio/equity/freshness scalar adapters, and oversized saved
risk-anchor recovery, plus finite cooldown-range overflow. Invalid inputs cannot erase health errors or re-anchor losses.
Valid numeric adapters and all strategy/risk policies remain; no enhancement,
dependency, live execution or historical-state migration is included.

40 new regression/control methods; 2,870 total tests. See CHANGELOG_v2.5.79.md,
DEEP_AUDIT_REPORT_v2.5.79.md and VALIDATION_REPORT_v2.5.79.txt. All 857 prior scenario
comparisons remain identical (856 successes, one expected range refusal); a separate
294-case scalar matrix passes. Back up runtime evidence and extract fresh. Real
broker replay and native Windows/MT5 shadow acceptance remain open gates.
This is not bug-free, security, profitability or broker-fill certification.

## v2.5.78 Simulation arithmetic and retained evidence

Corrects recoverable simulation under/overflow, single-rounded empirical percentiles,
complete retained-population summary checks and the chart's subnormal sample median.
The fixed-fraction IID model, terminal risk, workload limits and chart labels remain.
No enhancement, strategy tuning, dependency, live execution or history migration.

**43 new regression/control methods; 2,830 total tests.** See
CHANGELOG_v2.5.78.md, DEEP_AUDIT_REPORT_v2.5.78.md and
VALIDATION_REPORT_v2.5.78.txt. Prior 707 comparisons are identical; 150 further
simulation pairs are independently reviewed, including one required range refusal.
Regenerated numeric paths may differ from old rounded arithmetic. Back up evidence,
extract fresh and preserve old identities. Real broker replay and native Windows/MT5
shadow validation remain open gates; this is not bug-free or profitability proof.

## v2.5.77 Timed backtest artifact coherence

Rejects contradictory timed exit/holding, bracket fill, raw P&L, displayed R:R and
excursion evidence across analysis, partial tails, publication and HTTP reads.
Untimed historical compatibility remains explicitly less corroborated. No fill
policy, strategy tuning, enhancement, dependency or data/model migration.

**40 new regression/control methods; 2,787 total tests.** See
CHANGELOG_v2.5.77.md, DEEP_AUDIT_REPORT_v2.5.77.md and
VALIDATION_REPORT_v2.5.77.txt. All 707 valid frozen comparison cases are identical.
Back up evidence and extract fresh. Real broker replay and native Windows/MT5 shadow
validation remain open gates; internal coherence is not fill authentication.

## v2.5.76 Shared statistics and drift integrity

Corrects double-rounded shared means and profit factors, refuses nonzero numeric
underflow instead of inventing flat performance, and consistently rejects non-real
scalar evidence. Drift controls use genuine integers and quarantine unrepresentable
recent/baseline means. No feature, strategy tuning, live execution or data migration.

**38 new regression/control methods; 2,747 total tests.** See
CHANGELOG_v2.5.76.md, DEEP_AUDIT_REPORT_v2.5.76.md and
VALIDATION_REPORT_v2.5.76.txt. Raw arithmetic diagnostics may change at rounding
boundaries; unsupported scalar coercion is intentionally rejected. Back up evidence,
extract fresh and preserve old report identities. Real broker replay and native
Windows/MT5 shadow acceptance remain open gates; this is not bug-free certification.

## v2.5.75 Walk-forward selection and fold integrity

Stops display rounding from choosing thresholds, protects later folds from caller
source mutation and avoids recoverable SEM/selection-score/quantile failures.
A positive validation fraction leaves at least one training-window entry bar.
Candidate diagnostics retain measured precision; discrete fold/control arguments
require genuine integers. Existing selection formula, fallback and fill policies
remain unchanged; timing/censoring integration controls are retained.

**43 new regression/control methods; 2,709 total tests.** Read
CHANGELOG_v2.5.75.md, DEEP_AUDIT_REPORT_v2.5.75.md and
VALIDATION_REPORT_v2.5.75.txt. No enhancement, dependency, live execution or
ledger/model migration. Back up evidence and extract fresh. Real broker replay
and native Windows/MT5 shadow validation remain open gates.

## v2.5.74 Calibration evidence, uncertainty and numerical consistency

Closes missing-probability admission bypasses, point-to-lower-bound fallback,
contradictory custom estimates, extreme Wilson/ranking arithmetic and related
scalar-validation gaps. Tick replay now fails explicitly when nonzero R/evidence
would underflow to zero, matching event replay. Ordinary replay policies remain.

**46 new regression/control methods; 2,666 total tests.** Read
CHANGELOG_v2.5.74.md, DEEP_AUDIT_REPORT_v2.5.74.md and
VALIDATION_REPORT_v2.5.74.txt. Lower-bound providers must supply an estimate;
sample/group counts must be genuine integers. No new feature, dependency, live
execution or ledger/model migration. Back up evidence and extract fresh.
Real broker replay and native Windows/MT5 shadow checks remain open gates.

## v2.5.73 Replay admission, chronology and precise evidence

Rejects invalid plans before calibration/rebasing, captures owned replay data,
validates configuration eagerly and excludes post-gap-exit extremes from MFE/MAE.
Raw EventTrade values retain precision instead of rounding tiny prices/returns
away; exact-operand cash/R arithmetic handles recoverable intermediate failures.
Lifecycle, tick replay and paper-checker scalar boundaries are aligned.

**57 new regression/control methods; 2,620 total tests.** Read
CHANGELOG_v2.5.73.md, DEEP_AUDIT_REPORT_v2.5.73.md and
VALIDATION_REPORT_v2.5.73.txt. Strict integer/boolean configuration and full-precision
raw event outputs are intentional API corrections. No feature/live-order ability,
dependency or ledger migration added. Back up evidence and extract fresh.
Real broker replay and native Windows/MT5 shadow checks remain open gates.

## v2.5.72 Volume evidence and pre-score plan integrity

Corrects false flat-history OBV/MFI/VWAP direction, finite volume arithmetic,
and invalid raw detector geometry contaminating composite scores. Registry,
directional-score and confluence paths reject invalid geometry before it can
influence derived evidence. Numeric-text/Decimal public scoring adapters remain
supported through owned normalization; raw detector outputs must be real scalars.

**49 new regression/control methods; 2,563 total retained + new tests.**
Read CHANGELOG_v2.5.72.md, DEEP_AUDIT_REPORT_v2.5.72.md and
VALIDATION_REPORT_v2.5.72.txt. No feature or execution capability was added.
Tracker schema/history and microsecond precision constraints remain unchanged.
Back up evidence and use a fresh extraction. Actual broker replay and native
Windows/MT5 shadow checks remain required; not a whole-software bug-free claim.

## v2.5.71 Remaining span-EMA consumers and confluence safety

All 32 remaining direct span-based EWM sites now use shared positive-price or
signed-oscillator EMA arithmetic. Corrects span=1 cancellation, Triple Confluence
zero-baseline crashes, extreme percentage overflow and finite volume-mean loss.
No new strategy, execution capability or feature; Wilder/alpha RSI smoothing is
unchanged. Zero volume baseline supplies no ratio evidence, so emits no setup.

**43 new regression/control methods; 2,514 total retained + new tests.**
Read CHANGELOG_v2.5.71.md, DEEP_AUDIT_REPORT_v2.5.71.md and
VALIDATION_REPORT_v2.5.71.txt. Back up evidence and extract into a fresh directory.
Tracker schema/history and microsecond precision contract remain unchanged.
Real broker replay and native Windows/MT5 shadow validation remain open gates;
this is not a whole-software bug-free or profitability certification.

## v2.5.70 Peer moving-average and stored-evidence corrections

Extends stable price EMA arithmetic to MA/RSI and candle matrix. Corrects
VWMA scale loss, flat-history WMA/HMA drift and avoidable HMA overflow.
Tracker recovery rejects overflowing JSON numbers and malformed MIRROR
snapshots before publication or audit promotion. No new feature or execution.

**43 new regression/control methods; 2,471 total retained + new tests.**
Read CHANGELOG_v2.5.70.md, DEEP_AUDIT_REPORT_v2.5.70.md and
VALIDATION_REPORT_v2.5.70.txt. Back up state/audit evidence and extract into a
fresh directory. Schema 3 and microsecond identities remain unchanged;
corrupt state requires verified review, not deletion or automatic repair.
Other legacy EMA paths are not comprehensively corrected by this scope.
Real broker replay and native Windows/MT5 shadow checks remain required.

## v2.5.69 Precision and tracker publication-boundary corrections

Corrects small-spread standard deviation, subnormal midpoint rounding, scoped
signal-filter EMA/HTF numerical errors and tracker prevalidation boundaries.
Missing gap lists no longer mean observed absence. Invalid incoming packets do
not drain older pending publication. Consumed tracker values are normalized.

**2,428 passing tests, including 59 new regression/control methods.**
Read CHANGELOG_v2.5.69.md, DEEP_AUDIT_REPORT_v2.5.69.md and
VALIDATION_REPORT_v2.5.69.txt before use. Tracker timestamps explicitly require
microsecond precision; existing finer-precision state requires backup-based
verified recovery review, not automatic rekeying/deletion. No new execution
capability or automatic history migration. Real broker replay and native
Windows/MT5 shadow validation remain open gates before enhancements.

## v2.5.68 Pre-enhancement research integrity corrections

Corrects SMC event chronology, liquidity confirmation windows, raw-price
Fibonacci/SMC decisions, tiny-range ratios and finite numerical arithmetic.
Public SMC/Fibonacci inputs share an owned UTC OHLC(V) validation boundary.
Equal pivots no longer imply a bearish trend; mature flat ADX is zero under
the existing shared SMA convention. Invalid conditional research plans are
omitted. No live order execution or automatic history migration was added.

**85 new regression/control tests; 2,369 total retained + new tests.**
Read CHANGELOG_v2.5.68.md, DEEP_AUDIT_REPORT_v2.5.68.md and
VALIDATION_REPORT_v2.5.68.txt before use. New numerical evidence can differ
from old persisted evidence. Back up state and extract into a fresh directory.
Synthetic replay is not broker validation; intended-broker Windows/MT5 shadow
testing is still required before further enhancements or any deployment decision.

## v2.5.67 Local candle arithmetic and consumed-input integrity

Shared candle features retain measured ranges with explicit zero-range handling.
Local rules avoid price-epsilon distortion, pin-bar threshold rounding and
midpoint overflow; their six consumed rows are validated/captured once.
Real scalar inputs, rule names, scores and thresholds are preserved.
**Four-Price Doji still uses its explicit 1e-10 tolerance. Local rules do not
attest freshness/finality; existing stored candle history is not repaired.**
See CHANGELOG_v2.5.67.md and DEEP_AUDIT_REPORT_v2.5.67.md. Frozen replay
and native intended-broker Windows/MT5 shadow validation remain required.

## v2.5.66 Scoped readiness and conservative research cache reuse

Fast readiness now checks structure/index/minimum spacing and declares that it
skips content validation. Requirements/flags are explicit; nominal age decisions
use exact Timedelta comparisons. Research builders receive owned canonical
OHLC[V], with direct source SHA-256, mutation checks and detached report output.
Cache reuse binds process-local callable, explicit context and current payload.
**Hashes are not authentication. Fast mode still needs trusted value validation;
cache callers must supply changing parameters and treat returned hits as immutable.**
Legacy caches rebuild. Nominal broker-calendar assumptions and strategy rules are
unchanged. See CHANGELOG_v2.5.66.md and DEEP_AUDIT_REPORT_v2.5.66.md;
frozen replay and native Windows/MT5 broker shadow validation remain required.

## v2.5.65 Validated candle gates and raw threshold evidence

Candle gates reject non-finite/out-of-range/nonscalar consumed values and
cross-check declared full matrix metadata. Known labels, explicit nonempty
requirements, owned selected OHLC frames and unrounded row/aggregate scores
prevent malformed input and rounding-driven decisions. Price/ATR/EMA exports
retain source precision; periods, thresholds and weights remain unchanged.
**Minimal adapters still supply trusted coverage. Contract consistency is not
market provenance, candle finality or freshness, and coverage policy is unchanged.**
Rebuild previously rounded full matrices; old/new threshold replay and native
Windows/MT5 intended-broker shadow validation remain required. See
CHANGELOG_v2.5.65.md and DEEP_AUDIT_REPORT_v2.5.65.md.

## v2.5.64 MA/RSI precision and finite dashboard evidence

MA/RSI price values retain source precision; adaptive comparisons and scored EMA
slopes no longer consume rounded values. Scaled VWMA/WMA/KAMA arithmetic avoids
related weighted-sum hazards; normalization uses actual positive ATR/variation.
Provided OHLCV and indexes are validated and copied before analysis, with batch
capture before evaluation. Unknown labels and malformed short data now reject.
**The existing 220-bar readiness, true-zero-range ATR proxy and pivot/age policies
remain. This is not candle-finality, broker-readiness or profitability certification.**
API prices carry more precision; display formatting is unchanged. See
CHANGELOG_v2.5.64.md and DEEP_AUDIT_REPORT_v2.5.64.md. Frozen old/new
replay and native Windows/MT5 broker shadow validation remain required.

## v2.5.63 Finite indicators and truthful HTF candle direction

Doji candles no longer create a false bearish bias. Shared RSI arithmetic fixes
positive-gain/zero-loss windows; shared SMA-ADX fixes equal-movement ties and
price-unit denominator distortion. Regime/HTF boundaries validate owned OHLC
and aware, ordered indexes before scoring; regime needs 28 bars for SMA-ADX.
**Corrected values can change selected signals. This is not platform-Wilder ADX
certification, candle-finality attestation or a new missing-data fail-closed policy.**
Caller smoothing, thresholds and EMA seeding remain unchanged. See
CHANGELOG_v2.5.63.md and DEEP_AUDIT_REPORT_v2.5.63.md. Frozen replay and
native Windows/MT5 intended-broker shadow validation remain required.

## v2.5.62 Explicit regime routing and stable owned batches

Unknown/missing regimes cannot silently allow strategies. Routing validates
categories/grades/text and optional timeframe declarations, captures one regime
name per batch, copies candidates/context and checks custom decision contracts.
Configured range phrases tolerate ordinary whitespace/case variation. Valid
family sets, grades and custom evaluate hooks remain supported.
**Family routing is not trade approval or verified market-data readiness. Routed
objects are now copies; custom policies and copy implementations remain trusted.**
See CHANGELOG_v2.5.62.md and DEEP_AUDIT_REPORT_v2.5.62.md. Frozen old/new
routing comparison and native Windows/MT5 broker shadow validation remain gates.

## v2.5.61 Positive voter quorums and early configuration rejection

Only positive representable category evidence can satisfy quorum. Direct voting
rejects invalid confidence, categories, sides and supplied rich metadata. Genuine
positive integer quorum settings are checked before scanner feed/GUI/ledger
constructors. Small-evidence margins use the actual total; balanced evidence has
no preferred-side group count. Weights, category caps and conflict ratio remain.
**Distinct category groups are not proven statistically independent, and vote
scores are directional margins, not win probabilities. Lightweight inputs still
need upstream qualification; absent optional fields are not attested.**
See CHANGELOG_v2.5.61.md and DEEP_AUDIT_REPORT_v2.5.61.md. Frozen old/new
voter replay and native Windows/MT5 broker shadow validation remain required.

## v2.5.60 Ranking hierarchy and honest confluence evidence

Ranking now enforces documented grade → type → confidence priority, with stable
ties and validated copied candidates. Confluence rejects malformed weights and
routing, distinguishes absent evidence from balanced evidence, labels HTF-only
context and publishes descriptive complementary directional shares. Guidance
is risk-review language, not Trade LONG/SHORT only or a win-probability claim.
**No evidence means a null score; external readers must support this. Ranking
can change selected setups and needs frozen old/new replay comparisons.**
Weights, session policies, sizing and database schemas remain unchanged. See
CHANGELOG_v2.5.60.md and DEEP_AUDIT_REPORT_v2.5.60.md. Native Windows/MT5
and intended-broker shadow validation remain gates before enhancements.

## v2.5.59 Validated scoring inputs and staged signal batches

Direct recalibration rejects invalid confidence/context instead of disguising it
with score clamping. Scoring snapshots normalize numeric text, validate metadata
and detach key levels. Signal/group timeframes must agree; all groups are scored
before dedup claims. Direct ATR adjustment rejects invalid inputs and generated
levels, while the master filter still preserves structural detector levels.
**These are arithmetic directional scores, not calibrated win probabilities.
Claims remain instance-local and are not a whole-batch transaction.** No session,
strategy, execution or schema expansion. See CHANGELOG_v2.5.59.md and
DEEP_AUDIT_REPORT_v2.5.59.md. Native Windows/MT5 and broker shadow validation
remain required before enhancements.

## v2.5.58 Consistent live evaluation clocks and atomic deduplication

Live filters use one validated aware UTC instant for session and dedup decisions.
Exact integer buckets retain long-window claims until expiry, and instance-local
locked claims prevent concurrent same-slot emissions. Malformed filter settings
and unsupported clock precision are rejected. Portfolio clocks normalize before
SQL; radar defaults to nominal candle completion rather than opening time.
**Session policies are deliberately not harmonized; nominal completion is not
broker finality, and dedup is neither durable nor cross-process.** No strategy,
execution, schema or history expansion. See CHANGELOG_v2.5.58.md and
DEEP_AUDIT_REPORT_v2.5.58.md. Native Windows/MT5, frozen replay and broker
shadow validation remain required before enhancements.

## v2.5.57 Closed-candle session clocks and contained UTC ranges

Legacy session/day profiles, killzones, composite-score timing factors and Asian
fade eligibility now evaluate source open +nominal timeframe: the instant the
completed candle's data becomes available, not its opening tag. Source timestamps
remain unchanged. Session ranges include only fully-contained closed candles;
partial-boundary bars cannot contaminate Asian/London OHLC. The 09-12 UTC London
continuation is no longer labelled the 21-22 dead zone, without changing its
confidence weight. Asian fade retains exact 08:30 inclusion but excludes later
sub-minute instants. No window/score-weight expansion or execution was added.
**These are nominal fixed-UTC research clocks, not broker finality/calendars,
actual polling/quote time or a harmonized DST-aware live admission policy.**
See CHANGELOG_v2.5.57.md and DEEP_AUDIT_REPORT_v2.5.57.md. Frozen replay,
broker calendar/DST and native Windows/MT5 demo-shadow validation remain gates.

## v2.5.56 Validated legacy replay history and timing evidence

Public legacy replay validates the whole OHLC history before scanning, normalizes
finite scalar data into a detached UTC snapshot and rejects ambiguous ordering,
invalid geometry/cadence and malformed auxiliary values. Detector errors now
abort instead of publishing partial evidence. Current-bar candidates are copied
and validated before dedup/simulation; trade timestamps retain UTC precision with
explicit nominal decision and entry-bar times. Detector prefixes do not inherit
future-tail metadata. Standalone history loads request closed candles and record
pre-load cutoff/coverage statuses; nominally forming/future bars are rejected.
**Nominal fixed-UTC closure is not broker calendar/fill authentication. Direct
offline replay has no wall-clock cutoff unless as_of is supplied.**
No strategy/execution expansion or historical repair; schemas remain 4/3/3.
See CHANGELOG_v2.5.56.md and DEEP_AUDIT_REPORT_v2.5.56.md. Native Windows/MT5,
calendar/DST, frozen replay, concurrency and broker-shadow validation remain gates.

## v2.5.55 Bounded Monte Carlo accounting and honest scenario display

Hypothetical two-point IID simulations validate native inputs and workload before
RNG allocation. Raw terminal balances drive probabilities/percentiles; finite
risk and convex interpolation avoid intermediate overflow. Only ten selected
paths are retained, with aligned first-50-trade marks and absorbing nonpositive
balances (debt is preserved, not clamped). Explicit simulation schema/inputs and
sample indices make new-packet accounting checkable. Legacy packet shapes remain
readable but carry less evidence. Dashboard uses a true displayed-sample median,
not a mean or claimed population median, and describes terminal half-balance
risk accurately. No calibrated prediction, strategy or broker execution added.
**This model omits costs and serial dependence; its inputs remain rounded report
statistics. Its percentiles are hypothetical, not evidence of profitability.**
See CHANGELOG_v2.5.55.md and DEEP_AUDIT_REPORT_v2.5.55.md. Native Windows/MT5,
frozen replay and broker demo-shadow validation remain pre-enhancement gates.

## v2.5.54 Finite backtest evidence and validated result readers

Legacy analysis rejects contradictory terminal outcomes and malformed evidence.
Finite sums, means, profit factor and exact-operand cumulative R preserve small
cancellation residuals; replay retains raw R and sub-cent excursions. No resolved
support means unknown win rate/expectancy, not zero. Saved/memory result readers
validate support, retained evidence and complete provenance before HTTP success;
strict bounded JSON rejects duplicate keys and non-finite values. The dashboard
labels historical gross/input-order R, displays undefined metrics as unknown and
replaces win-rate-only profitability verdicts with descriptive observed R.
**Internal consistency/configuration hashes do not authenticate broker fills or
prove profitability. Complete-tail recomputation applies only to <=100 records.**
No automatic artifact/history repair, strategy expansion or order execution.
Schemas stay 4/3/3. See CHANGELOG_v2.5.54.md and DEEP_AUDIT_REPORT_v2.5.54.md.
Native Windows/MT5, frozen replay and broker demo-shadow validation remain gates.

## v2.5.53 Standalone backtest cancellation and replay boundaries

Standalone MT5-history backtesting validates and detaches configuration before
SDK allocation. Cancellation checkpoints cover loading, final scan, cleanup,
analysis and the pre-publication boundary; old artifacts remain on observed
cancellation. Feed cleanup also covers failed connect, preserves primary errors
and never treats cleanup-only failure as success. Replay includes the last fully
available forward window and expiry indices reference the actual mark bar.
**Cancellation is cooperative, not native-call/write interruption; a request
after the last checkpoint cannot retract a completed publication.**
The shared live-server MT5 backtest API remains disabled. Schemas stay 4/3/3;
no strategy threshold or execution expansion. See CHANGELOG_v2.5.53.md and
DEEP_AUDIT_REPORT_v2.5.53.md. Native Windows/MT5, frozen replay comparisons,
sustained concurrency and recovery validation remain enhancement gates.

## v2.5.52 Coherent readers and exact UTC risk timing

Risk evaluation derives validation, exposure, weekly marks, streaks and session
counts from one materialized trade read. Summary trades/candle/logic counts use
one SQLite statement, including empty ledgers. Exact microsecond UTC ordering
replaces second-truncated SQL loss ordering; ties still use descending trade ID.
Shared stored-time parsing rejects unsupported fractions before truncation while
preserving explicit legacy naive-as-UTC and strict aware identity conventions.
OPEN rows carrying final closure fields block risk as contradictory evidence.
**A coherent snapshot is not a reservation or a guarantee of freshness after
return. Final admission retains its separate owned writer transaction.**
Schemas stay 4/3/3; no strategy or threshold/execution expansion. See
CHANGELOG_v2.5.52.md and DEEP_AUDIT_REPORT_v2.5.52.md. Native Windows/MT5,
long contention/large-history and coordinated recovery validation remain gates.

## v2.5.51 Native outcome readers and finite risk totals

Paper summaries reject corrupt resolved numbers/signs instead of SQL coercion,
NULL omission or non-finite totals. Summary and weekly-risk sums preserve finite
cancellation residuals. Drift quarantines stored TEXT/BLOB P&L rather than
coercing it. Risk checks reject non-native stored P&L/risk and expose invalid
aggregate metrics as unknown (null), not trustworthy zeros. Censored-profit,
window and threshold policies are unchanged. No historical data is rewritten.
**These are numeric-integrity checks, not fill/geometry provenance verification.**
Schemas stay 4/3/3; no strategy or execution expansion. See CHANGELOG_v2.5.51.md
and DEEP_AUDIT_REPORT_v2.5.51.md. Windows/MT5, concurrency and coordinated
recovery plus broker demo-shadow validation remain pre-enhancement gates.

## v2.5.50 Executable price-mark excursion floors

Normal closure and monitoring include the accepted executable price in MFE/MAE,
even if supplied extrema omit it. Larger valid history remains; roundoff-equivalent
peaks do not churn. Management milestones use the merged mark floor in the same
transaction. Legacy NULL starts at zero but a known nonzero mark raises its peak.
ERROR sentinel prices are not ordinary excursion evidence; corrupt ERROR data
retention is unchanged. Monitoring now shares geometry/opening/mark validation.
**These are lower bounds, not reconstruction of unseen intratrade highs/lows or
proof of broker fills. EXPIRED remains censored, not a resolved WIN/LOSS.**
Schemas stay 4/3/3; no execution, strategy or threshold expansion. See
CHANGELOG_v2.5.50.md and DEEP_AUDIT_REPORT_v2.5.50.md. Native Windows/MT5,
concurrency, coordinated recovery and broker-shadow validation remain gates.

## v2.5.49 Final gross outcome consistency

Normal closures validate stored executable geometry, opening time and gross R
against exit price. The checker shares stored geometry/time validation. Partial
manual exits, censored signed EXPIRED marks, broker precision and legacy UTC
opening stamps remain supported. ERROR evidence retention and quote fences stay.
**pnl_r is gross price-mark R, not fees/swaps/commissions-adjusted net P&L.**
These checks do not prove a broker fill, trigger or horizon outcome; historical
rows are not automatically repaired. Schemas stay 4/3/3; no execution/strategy
expansion. See CHANGELOG_v2.5.49.md and DEEP_AUDIT_REPORT_v2.5.49.md.
Native Windows/MT5, sustained contention and coordinated recovery remain gates.

## v2.5.48 Final excursion validation and explicit data errors

Normal outcome closures reject corrupt stored peaks. Explicit ERROR closure can
retain original invalid SQLite evidence while marking affected audit metrics
unknown (null) with integrity/type metadata. Valid extrema still merge; legacy
NULL defaults remain. Checker and monitoring share native stored-peak validation.
Closure/watermark/outbox atomicity and quote fences are unchanged.
**Raw ERROR rows are not automatically JSON-safe or performance evidence.**
Late commit errors still require quarantine/reopen and coordinated review.
Schemas stay 4/3/3; no strategy/execution expansion. See CHANGELOG_v2.5.48.md
and DEEP_AUDIT_REPORT_v2.5.48.md before upgrade. Native Windows/MT5, sustained
contention, hard-link backup compatibility and coordinated recovery remain gates.

## v2.5.47 Atomic paper checks and advisory milestones

Monitoring price/peaks, check, watermark and new +1R/+2R review milestones now
share one owned transaction. Verified rollback permits same-quote recovery;
merged persisted peaks drive eligibility despite stale snapshots. The checker
uses an immutable acknowledgement only after commit. Corrupt stored peak types
are refused; legacy NULL defaults and boolean update_check remain supported.
Custom checker adapters need equivalent record_management_check semantics.
**Late commit errors still require quarantine/reopen and persisted-state review.**
Atomicity is per trade observation, not an entire tick batch or cross-file audit.
Schemas stay 4/3/3; no strategy thresholds/execution changed. See
CHANGELOG_v2.5.47.md and DEEP_AUDIT_REPORT_v2.5.47.md before upgrade.
Native Windows/MT5, sustained contention and coordinated recovery remain gates.

## v2.5.46 Fatal scanner handling and confirmed error events

A quarantined ledger now stops the paper scanner immediately instead of retrying.
Read-only ledger status detects an original commit/rollback error on its first
fatal cycle. Diagnostic failures preserve the primary exception and stop rather
than continuing with a stale view; final cleanup retains a specific fatal reason.
Checker ERROR closures are reported only after confirmed persistence, never on
rejected or exceptional closes. Healthy-ledger recoverable errors retain backoff.
**Inspect persisted state before explicit restart/reopen:** stopping is not proof
of rollback. Schemas stay 4/3/3; hard-link backup and native Windows/Tk/MT5/
coordinated recovery gates remain. See CHANGELOG_v2.5.46.md and
DEEP_AUDIT_REPORT_v2.5.46.md before replacing code.

## v2.5.45 Persistent ledger transaction quarantine

Failed rollback or uncertain commit quarantines the ledger before best-effort
close. Managed data/risk/drift consumers refuse reuse; explicit close can retry
cleanup but does not rehabilitate the instance. Event writes own their SQLite
transaction and cannot commit unrelated pending work. BEGIN recovery and active
transaction checks preserve original errors and annotate secondary failures.
**Broker reconnect is not recovery:** explicitly restart/reopen and inspect
persisted signals/trades/outbox before retrying. A late commit error may have
persisted data. Schemas stay 4/3/3; existing hard-link backup and Windows/MT5/
coordinated recovery gates apply. See CHANGELOG_v2.5.45.md and
DEEP_AUDIT_REPORT_v2.5.45.md before replacing code.

## v2.5.44 Ownership binding durability and compatibility

Process-local verification is published only after binding validation, commit
and connection cleanup succeed. Late errors revoke access even when ownership
was persisted; a fresh explicit same-owner bind validates/reuses that generation.
Binding and guarded access refuse unsupported versions, missing required tables,
known paper hybrids and invalid export metadata. Validation is repeated after
the writer reservation. These are known-schema guards, not file authentication.
Schemas stay 4/3/3; hard-link backup requirements and Windows/MT5/recovery gates
remain. See CHANGELOG_v2.5.44.md and DEEP_AUDIT_REPORT_v2.5.44.md before upgrade.

## v2.5.43 SQLite failure and cleanup attribution

Operation errors survive secondary rollback/close failures. Requested cleanup
continues after failed or interrupted rollback; secondary failures are attached
as exception notes on Python 3.11+. Cleanup-only failures still propagate.
**A reported error after commit does not prove the write was rolled back:**
inspect persisted state before retrying. Cleanup attempts are not guaranteed
native disposal. Schemas stay 4/3/3; v2.5.42 hard-link backup requirements apply.
See CHANGELOG_v2.5.43.md and DEEP_AUDIT_REPORT_v2.5.43.md before upgrading.
Native Windows/MT5, sustained contention and coordinated recovery remain gates.

## v2.5.42 Atomic SQLite recovery publication

Backup copies are staged, standalone, checked, closed and file-fsynced before
atomic no-overwrite publication. Unique names preserve retry evidence; retention
protects the current copy against future timestamps and skips nonregular paths.
Migration and standalone backup capture hold SQLite writer reservations.
**Requires trusted local same-filesystem hard-link support; otherwise backups
fail closed.** Hidden crash orphans are not completed backups. Schemas stay
4/3/3; native Windows/MT5 and coordinated recovery validation remain required.
See CHANGELOG_v2.5.42.md and DEEP_AUDIT_REPORT_v2.5.42.md before upgrading.

## v2.5.41 Paper migration and SQLite resource integrity

Paper schema/data/version changes now share an owned transaction instead of
executescript's implicit commit. Failed migrations roll back partial catalog
changes; concurrent readers do not see half-migrated state. A writer reservation
protects the pre-migration backup; unique names retain recovery evidence.
Known web databases are refused as paper ledgers, and SQLite setup/read failure
paths close their handles. Schemas remain 4/3/3. This is not power-loss or atomic
backup-publication certification. See CHANGELOG_v2.5.41.md and
DEEP_AUDIT_REPORT_v2.5.41.md before upgrade; preserve coordinated runtime state.

## v2.5.40 Generic sizing and stale estimate integrity

Decimal step flooring removes positive-epsilon risk/cap overruns. Finite
nonzero stop and returned-volume/risk checks prevent approved zero lots and
nonfinite reporting. Invalid requests now return 400/500. Optional sizing UI
clears stale estimates and ignores out-of-order/input/account/freshness-mismatched
responses; actual risk is labeled in account units, not assumed USD. This is
still generic advice, never broker qualification or execution authorization.
See CHANGELOG_v2.5.40.md and DEEP_AUDIT_REPORT_v2.5.40.md for precision,
compatibility and remaining native-broker validation limits.

## v2.5.39 HTTP write and confirmation boundaries

Strict origin scheme/host/port checks fail closed on malformed requests. A
loopback peer no longer bypasses write tokens for arbitrary Host names. Unicode
token comparison is controlled, and clear-data confirmation requires an exact,
unambiguous UTF-8 JSON object. Default local dashboard access remains supported.
This does not authenticate read endpoints or certify LAN/proxy exposure. Keep
the default loopback bind; review deployment security before wider access.
See CHANGELOG_v2.5.39.md and DEEP_AUDIT_REPORT_v2.5.39.md for compatibility.
Maintenance only; preserve coordinated runtime state before upgrade.

## v2.5.38 Runtime shutdown coordination

Concurrent and reentrant shutdown cannot release the directory lease while a
cancellation callback is still active. Registered workers avoid coordinator
self-drain waits; failed/contended shutdown retains ownership for explicit retry.
Timeouts are bounded by the platform threading range and malformed worker
registration fails early. False is not a successful shutdown. Callbacks must
remain bounded/cooperative; no threads are forcibly killed. See
CHANGELOG_v2.5.38.md and DEEP_AUDIT_REPORT_v2.5.38.md for operating limits.
Maintenance only; preserve coordinated runtime state before upgrade.

## v2.5.37 Configuration and provenance integrity

Strict native finite-JSON fingerprints, detached metadata snapshots and reserved
lineage protection prevent silent conversion and stale/overwritten provenance.
Offline research fingerprints now include active experiment/fold controls.
Valid native JSON hashes remain compatible; CLI hashes intentionally change.
See CHANGELOG_v2.5.37.md and DEEP_AUDIT_REPORT_v2.5.37.md for normalization,
identity and operational limitations. Maintenance only; preserve historical
reports and coordinated runtime state before upgrade.

## v2.5.36 Tick ingestion and replay integrity

Strict exact-byte tick CSV parsing, finite executable/configuration guards,
correct censoring when data ends before a declared horizon, preserved output
precision and atomic strict-JSON CLI result publication. CSV inputs require
exactly one explicit-offset ISO time or integer Unix-millisecond time_msc clock.
See CHANGELOG_v2.5.36.md and DEEP_AUDIT_REPORT_v2.5.36.md for compatibility and
remaining broker/coverage/soak validation limits. Maintenance only; no new strategy
or automatic execution. Preserve coordinated runtime state before upgrading.

## v2.5.35 Snapshot publication, cadence and MTF source integrity

Snapshots verify and parse the same CSV bytes and reject malformed schema/hash/quality/range/path data.
Publication uses TF.<sha256>.csv generations plus an atomic manifest pointer, preserving the last committed
snapshot when a new write fails. **Read manifest.file or use load_snapshot; do not assume a newly written
TF.csv.** Valid legacy schema-1 snapshots remain supported; old/orphan generations are retained, not deleted.

Quality checks detect invalid price types and shorter/nonintegral steps incompatible with a declared UTC
timeframe. Whole missing slots remain reported, not filled. MTF validates/copies sources and requires callback
histories to match contiguous source windows; unclosed auxiliary bars remain excluded. These checks do not
prove actual aggregation, broker daily/weekly DST/session schedules, candle finality or provider authenticity.

1117 tests pass including 42 new regressions; DB schemas remain web/paper/tracker 4/3/3. Stop all launchers
and back up/preserve the complete coordinated data/audit/risk/ownership set before upgrading. Reconcile
wrong cadence/precision/metadata against verified source data; do not resample or invent fields to hide
errors. See CHANGELOG_v2.5.35.md and DEEP_AUDIT_REPORT_v2.5.35.md for compatibility/retention/limitations.
No strategy/dependency/execution added. Windows/MT5 shadow/soak/recovery, calendar/source finality and
point-in-time out-of-sample evidence remain enhancement gates; live MT5 backtesting stays disabled.

## v2.5.34 Research inputs, calendar wiring and scoring integrity

Offline research CSVs now require unique unambiguous headers, explicit-offset microsecond-or-coarser
bar-open times, unique UTC instants and valid positive finite OHLC geometry. All auxiliary frames receive
the same checks. Timeframe names normalize consistently; duplicate declarations cannot overwrite sources.
Requested per-bar spread columns must exist and be valid. Valid unsorted rows remain sorted with disclosure.

--news-calendar is now honored for single-frame research at the decision bar close as well as MTF; missing
explicit calendar files fail input validation. Calibration scoring rejects bad rows instead of silently
shrinking its sample. Alternate stored ISO timestamp forms cannot bypass submicrosecond precision guards.
Research JSON uses strict atomic replacement; exact frame-byte hashes and timestamp/order semantics are
recorded. These prove consistency, not provider authenticity, timeframe cadence or closed-candle finality.

1075 tests pass including 45 new regressions; schemas remain web/paper/tracker 4/3/3. Stop all launchers and
back up/preserve the coordinated history/audit/risk/ownership set before upgrading. Reconcile naive times
using verified source offsets/DST; do not blindly append Z or truncate distinct stored instants. Valid
scoring formulas and CLI CWD-relative paths remain. See CHANGELOG_v2.5.34.md and DEEP_AUDIT_REPORT_v2.5.34.md.
No strategy/dependency/execution added. Broker Windows/MT5 shadow/soak/recovery, calendar coverage and
point-in-time out-of-sample evidence remain required before enhancements; live MT5 backtesting stays disabled.

## v2.5.33 Numerical reporting and acceptance boundaries

Forward-demo gates compare unrounded metrics with normalized limits, not display values. A 1.00004R
drawdown fails a 1R ceiling; a tiny positive expectancy is not rounded to zero before its gate. Reports
expose raw gate actual/limit values and acceptance_uses_unrounded_metrics. Rounded display values remain.

Shared finite statistics prevent representable means/sums/drawdown/profit-factor intermediates becoming
Infinity. Unrepresentable demo aggregates produce NOT_READY/data_errors/null metrics, not successful JSON
with non-finite numbers. Event summaries reject corrupt or contradictory outcomes rather than dropping
them. Genuine censored records remain excluded. Unknown rule provenance/malformed metadata cannot pass
integrity gates; invalid CLI settings are rejected instead of silently clamped.

1030 tests pass including 44 new regressions. Schemas remain web/paper/tracker 4/3/3; no strategy,
dependency or execution added. Stop launchers and back up/preserve all coordinated data/audit/risk/ownership
files before upgrading. Consumers must use acceptance_status/gates, not infer them from rounded displays.
The audit-order R curve remains **not actual account-equity drawdown**. Windows/MT5 broker shadow,
concurrency/recovery, point-in-time calibration and statistically valid out-of-sample evidence remain
required before enhancements. See CHANGELOG_v2.5.33.md and DEEP_AUDIT_REPORT_v2.5.33.md for details.

## v2.5.32 Calibration and persisted evidence integrity

Backtest sample gates now use actual selected-bin evidence, blocking prior-only or empty-bin forecasts
under a positive minimum. Saved calibration bins/probabilities are checked for internal consistency;
save is atomic; ambiguous hierarchical group keys are replaced with structured JSON arrays.

Drift validates completed status/sign/value/aware open-close chronology before sample/window selection,
quarantines corrupt evidence and orders windows by UTC instants. Stable means avoid finite-input overflow.
Forward-demo outcome CSVs reject ambiguous headers/rows/quotes, and their physical row order cannot alter
the report curve. The curve is explicitly **audit signal decision order**, not realized close-time equity.

986 tests pass including 41 new regressions; schema versions remain web/paper/tracker 4/3/3. Stop all
launchers, back up and preserve the coordinated data/audit/risk/ownership set before upgrading. Refit
inconsistent models from verified chronological evidence; reconcile legacy missing/naive close times,
do not delete history or guess offsets. Explicit min_calibration_samples=0 remains a research opt-out.
No strategy/dependency/execution added; Windows/MT5 shadow/soak/recovery and out-of-sample evidence remain
required before enhancements. See CHANGELOG_v2.5.32.md and DEEP_AUDIT_REPORT_v2.5.32.md for compatibility,
limitations and detailed reproductions. Live MT5 backtesting remains disabled for SDK ownership safety.

## v2.5.31 Point-in-time macro input and calendar binding

Optional gold-context CSVs now require explicit aware timestamps and unique headers/observation
instants; malformed records no longer silently overwrite fields or fall back to older rows. Numeric
text accepted by direct GoldContext validation is normalized before arithmetic. Booleans, NaT,
submicrosecond truncation and temporal/boolean Close values cannot become macro/technical numbers.
Relative gold-context paths resolve under the installed project, not a launcher's working directory.

build_gold_intelligence accepts explicit as_of/max_age_hours. Direct future/stale context is excluded,
not scored as fresh. Historical callers must pass their actual evaluation time. The packet adds
context_status and evaluated_utc; generated_utc remains the processing timestamp. Status is validated
observation availability, not source authentication/completeness. data_quality remains input availability.

Expected malformed/unreadable optional context is excluded at the CLI/web scan boundary with a public
warning and INVALID context status; technical scanning continues without invented macro evidence.
Unexpected programming failures still escape to the normal fail-closed scan handler. Source-quality
warnings do not fabricate a macro market-risk classification; inspect context_status and warnings.
This technical-only fallback is intentional because gold macro context is optional.

News CSV parsing rejects unterminated quoted records. Sidecar **or caller-supplied** coverage metadata
must match the exact CSV SHA-256; conflicting versions are refused. Missing files cannot be forced
available by a keyword. Boolean/overflowing windows are rejected; event/coverage comparisons avoid
boundary datetime overflow. Default missing/stale news permissiveness is unchanged; use explicit
news fail-closed/coverage flags when required. Malformed news files still prevent a cycle's approval.

945 tests pass including 46 new regressions. DB schemas stay web/paper/tracker 4/3/3; gold JSON packets
add the two diagnostic fields. No strategy, dependency or automatic execution added. Back up and stop
all launchers before upgrading; preserve coordinated history/audit/risk/ownership files. Convert actual
naive macro input times to verified offset/Z timestamps—do not just guess the host timezone. Calendar
hashes are consistency checks, not authenticity/completeness or impact-label validation. Provider,
per-metric publication-vintage, broker Windows/MT5 shadow/soak/recovery checks remain enhancement gates.

## v2.5.30 Broker specification, lot grid and risk precision

Broker fields are validated before float/int conversion can erase booleans, missing values,
non-finite numbers or fractional stop/freeze/digit constraints. The native feed returns no sizing
specification on malformed data; RiskManager also validates externally supplied specifications.
Native specifications carry the exact resolved symbol; a supplied scope mismatch blocks the plan.
Recognized gold aliases still work, but an unavailable non-gold/custom symbol no longer falls back
to XAUUSD. Unknown custom suffixes must resolve by their exact configured name.

RiskManager recomputes unrounded structural R:R from entry/SL/TP instead of trusting Pattern.rr's
rounded display or a supplied score. min_rr remains a **structural-level ratio**, not executable-fill
or all-cost R:R and not a calibrated probability. Spread remains included in default stop-risk sizing.
Invalid/boolean/missing/non-finite/nonpositive inputs and unsupported derived risk values fail closed.

Lot caps are applied before flooring to the volume step. Decimal step arithmetic removes the old
absolute epsilon that could promote a below-step amount. Lots, monetary risk and risk percentage
remain unrounded inside the plan/ledger; portfolio decisions also retain small exposure/loss values.
Display strings may still format cents/percentages. Consumers must not assume fixed decimal precision.
The original risk budget is rechecked before approval. Interrupted anchor writes restore prior state.

899 tests pass, including 42 new regressions and a real paper-ledger/portfolio precision integration.
Schemas remain web 4, paper ledger 3, tracker 3. No strategy, dependency or automatic execution added.
Stop all launchers, back up coordinated data/logs and preserve account/audit/history/risk bindings when
installing the full release. Existing stored rounded history is not retroactively reconstructed.

These are advisory estimates, not broker acceptance or guaranteed loss bounds: commission, slippage,
gaps, account margin, remaining directional broker volume and symbol/mode consistency need broker
review. The current sizing model uses a zero-origin step grid; unusual volume lattices require manual
validation rather than assuming acceptance. MT5 remains process-global; live-server backtesting stays
disabled. Windows/Python/Tk/MT5 broker shadow and native-symbol-spec tests remain enhancement gates.

## v2.5.29 Failed-construction cleanup and native connection state

This maintenance pass closes partially constructed scanner/ledger resources, rather than waiting
for a successfully constructed object's start() cleanup. SQLite schema-version inspection is now
inside the protected construction block; corrupt files and interrupted initialization close the
opened connection without rewriting the malformed source file or hiding the original exception.

Scanner instances are explicitly single-use. A repeated or concurrent start is rejected before
it can reconnect MT5, operate on a closed ledger or clean up another still-active start. Construction
no longer installs process-wide signal handlers. Main-thread start installs them temporarily and
restores previous handlers on success/failure/partial installation, unless a host deliberately
replaced one. Background embedding starts do not install process-wide handlers. Embedded hosts must
still own a runtime lease and request cooperative stop; construction is not a lease substitute.

Cleanup tracks feed, ledger and cached GUI invalidation separately. A failed step is reported and
can be retried explicitly without reclosing already completed resources. Once any cleanup begins,
the instance cannot be restarted. Failure does not prove that a native terminal was disconnected.
The GUI's native thread/window teardown remains a Windows integration test, not a new guarantee.

MT5 connection/resolution failures clear readiness and clean a successfully initialized session.
Disconnect clears readiness even when SDK shutdown raises and retains the cleanup obligation for
retry. A new initialize cannot proceed past an outstanding failed shutdown. Disconnecting an instance
that never initialized a session no longer calls global shutdown. **This is not independent SDK
session isolation:** keep one feed owner per process; live-server MT5 backtesting remains disabled.

Feed symbol/retry configuration, supported timeframes, positive integer bar counts, genuine boolean
closed_only and aware/nonmissing/ordered tick ranges are validated before contacting MT5. Invalid
history requests now raise ValueError rather than silently returning unavailable data or treating
text "False" as a boolean. Closed bars still default to position 1; explicit False requests forming
bars at position 0 and should not be used as closed-candle evidence.

857 tests pass, including 41 new resource/state/request/signal regressions. Schemas remain web 4,
paper ledger 3, tracker 3. No strategy, dependency or automatic order execution was added. Stop all
launchers, back up coordinated data/logs, preserve ownership/audit/risk/history bindings and install
the full release. Intended Windows/Python 3.12/Tk/MT5 broker start/stop/reconnect/shadow tests remain
required before enhancements; Linux tests and a mock SDK cannot certify native disconnect behavior.

## v2.5.28 Runtime ownership, shutdown draining and MT5 connection safety

The web server no longer initializes/migrates SQLite or starts the hourly exporter on import.
The normal launcher acquires the directory lease first; explicit `start_runtime(lease)` owns
initialization, tracker recovery and tracked workers. Imported WSGI hosts must call this startup
function once before serving requests, and drain its returned owner on shutdown. Do not use
multiple WSGI processes/workers with one live runtime. Failed startup blocks new runtime work.

Shutdown stops admission, requests cancellation and waits for registered workers and in-flight
Flask requests before releasing the lease. A 15-second drain timeout retains ownership while
work remains; it does not force-kill native calls. Retrying shutdown can complete the drain.
Process termination still relies on OS lock release and existing recovery protocols. A forked
child cannot reuse or unlock its parent's lease. Acquiring/closing a lease is thread-serialized.

Console-scanner signals now set cancellation flags only: they do not close SQLite/MT5 inside
an interrupted operation or acquire an Event lock in the signal handler. Idle waits check the
flag at most every 250 ms; active SDK/scan work must return first. `start()` always attempts
MT5 and ledger cleanup independently, then invalidates cached GUI output. Web scanner cleanup
also runs when shutdown arrives during initial MT5 connection, not just inside the scan loop.

**Behavior change:** live-server `/api/backtest/run` returns HTTP 409 and the run button is disabled.
Independent MT5Feed objects share process-global SDK state; a backtest disconnect could disrupt
the scanner. Connection isolation is not yet implemented, so the unsafe path is blocked. Existing
historical results remain viewable. Use saved closed-bar CSV history, for example:
`python research_backtest.py history.csv --timeframe M15 --output data/offline_research_results.json`.
Set realistic spread/slippage/commission inputs. This separate report is not automatically loaded
into the legacy web backtest page. Do not reconnect/delete locks to bypass the restriction.

816 tests pass (32 new regressions); schemas remain web 4, paper ledger 3 and tracker 3. No new
strategies, dependencies or automatic order execution were added. Stop all launchers, back up
coordinated data/logs, install the full build while preserving ownership/history/risk bindings,
and hard-refresh the browser. Validate normal start, Ctrl+C, stuck-worker handling and shutdown
on the intended Windows/Python/Tk/MT5 broker setup before further enhancements. Linux fixtures
and mocked Windows locking are not broker/demo-fill or native Windows certification.

## v2.5.27 Unified live freshness, coherent charts and alert safety

The remaining dashboard/terminal routes now use the same fail-closed completed-cycle
view as dedicated packets. A fresh polling timestamp cannot hide a stale broker quote:
quote age is capped at 30 seconds, scan age at max(3 × scan interval, 15 seconds), with
one-second future tolerance. Invalid account/symbol context, quote geometry, non-finite
or malformed payloads, failed cycles and shutdown requests suppress usable live values.

GET /api/state and /api/terminal/snapshot continue returning JSON with HTTP 200 while
unavailable, but ready/connected are false, stale is true, quote values are zero and live
decisions/account context are empty. Chart responses likewise return no cached bars.
The opportunity list/summary, confluence/regime and system status use that same view;
stale opportunity CSV export is refused with 503. This readiness is publication freshness,
not strategy release approval, guaranteed full timeframe coverage or broker authentication.
Internal AI evidence is no longer duplicated into every ordinary /api/state response.

Quotes and charts are prepared/validated before a combined state→chart lock commit. A
publication ID lets clients identify a completed generation. Readers cannot pair partially
published new charts with an old quote through the guarded combined read. Freshness is
rechecked after lock waits. Invalid preparation leaves both stores unchanged. Chart prices
retain source precision and responses identify the resolved broker symbol rather than
hard-coding XAUUSD. Source closed-bar selection/fresh-frame checks remain in the feed layer.

The dashboard and Studio use the bundled /static/live_safety.js (no CDN). They reject stale
responses, time out polls after five seconds, check freshness on a one-second timer and
clear current quote/selection/chart displays on failure. Delayed poll or old-timeframe chart
responses cannot overwrite a newer request. Quote alerts require a fresh observation; repeated
polls of the same broker timestamp do not recheck them. Cross-alert baselines reset after a
detected outage or scope change; the first recovery quote is not a fabricated cross through
missing data. Above/below level alerts may fire on a genuinely fresh recovery quote. Alerts
are paused during replay. Historical drawings/logs/replay remain historical, not live authority.

Aware chart timestamps are parsed without appending a second timezone suffix. Invalid or
unsupported chart requests clear the old chart and display an error, rather than relabeling
old bars with a new timeframe. Only configured server chart timeframes are available; this
maintenance release does not expand analysis/timeframe coverage. Disconnect exceptions now
report the original traceback even if no earlier loop error imported traceback.

784 source tests pass, including 33 new pure-view, real Flask HTTP, concurrent publication,
shutdown and actual JavaScript-function regressions. Schemas are unchanged: web DB 4,
paper ledger 3, tracker 3. No strategy or automatic order-execution capability was added.

**Upgrade:** stop all writers, back up coordinated data/logs, preserve ownership and audit
bindings, install the complete release including static/live_safety.js, and hard-refresh
browser pages. Do not delete metadata or reset risk history to bypass a guard. Existing web
schema-4 state needs no new migration. Earlier schema upgrades/adoption procedures still apply.
Run normal requirements installation before Python tests; Flask HTTP tests use the existing
Flask dependency. Node.js is needed for browser-function tests (they skip if Node is absent).

Linux synthetic testing, including a Flask test client, is not actual Windows/Tk/MT5 startup,
native notifications, browser rendering, physical power-loss or demo-fill validation. Browser
clock synchronization/timer scheduling, realistic data volumes and broker soak tests remain
important. A publication is a recent sampled observation, not a continuously confirmed broker
connection, complete tick path, trade approval or proof of profitability.

## v2.5.26 Coherent snapshots, stale endpoints and interruption recovery

This maintenance pass replaces the web export's mixed-read/multi-file authority with
one `data/research_export.json` document. Setups, signals and analytics come from one
SQLite transaction. Cooperating exports, clear and DB writers are serialized through
an IMMEDIATE writer reservation until publication completes. The complete document
is atomically replaced and contains a content checksum, export ID, scope metadata,
persistent history ID, clear generation, storage revision and explicit signal truncation.

The old setups/signals/analytics export files remain **non-authoritative compatibility
mirrors**. Their common export ID lets readers notice mixed generations, but they are
not one atomic set. If a mirror fails after the authoritative file succeeds, export
returns a warning (also shown by the dashboard). Use the authoritative bundle instead.

Read a saved bundle through `database.read_research_export()` or the running web server's
GET `/api/db/export/snapshot`. The reader requires verified DB ownership, validates the
checksum/schema/counts/analytics/scope, rejects exports from before clear or ahead of a
restored DB, and reports MATCHES_STORED_REVISION versus HISTORICAL_SNAPSHOT. Neither label
means live prices, broker fills or trade approval. A checksum is not a broker signature.
The bundle is not a full DB backup: quotes are counted but not included, and signals are
limited to the newest 10,000 with an explicit truncation flag. A 64 MiB file limit applies.

**Upgrade:** stop every writer and back up coordinated data/logs before installing.
Web scanner.db advances 3 -> 4 with a retained pre-migration backup. Existing owner IDs,
rows, outcomes and risk history are preserved. A separate export-state UUID/revision is
initialized; revision 0 is the migration baseline, not evidence of an empty database.
Paper ledger and FVG tracker remain schema 3. Unknown ownership still requires the
v2.5.25 deliberate legacy-adoption procedure; this upgrade never silently adopts it.
Do not run old and new writers together or delete metadata to bypass a failure.

Clear still backs up first. Its clear-generation increment and row deletion commit in
one transaction; failed clear rolls both back. Old export files remain historical
artifacts, but the guarded reader refuses them after clear. Regenerate after a deliberate
clear. Never clear risk or research history merely to force signals.

Live packet endpoints no longer load saved disk files. They return only a completed
in-memory web scanner cycle with valid account/symbol context, scan age and broker quote
age (30 seconds maximum), otherwise 503. A startup, stale feed, failed cycle or account
mismatch cannot revive old disk packets. Packet-level readiness is not promoted to true.
The web AI export also uses that completed cache. Standalone file-based AI exports remain
available but explicitly identify themselves as historical/not live-verified.

AI text output uses an atomic UTF-8 write and UTC microsecond/UUID filenames; repeated
clicks cannot overwrite an earlier same-second export. Failed publication cleans the
temporary file. Abrupt process death can leave an orphan temporary file; it is not used
as authoritative data. Retain/inspect it rather than deleting lock, audit or risk state.

751 source tests pass, including 56 new snapshot, migration, race, corruption, live-endpoint,
AI-text and abrupt-process-exit/WAL recovery regressions. No strategy/execution enhancement.
Linux synthetic validation is not real Windows/MT5, physical power-loss, demo-fill or
production validation. Large in-memory exports can block scanner writes; broker soak,
Windows file contention and realistic history-size testing remain prerequisites.

## v2.5.25 Persistent web research account/symbol ownership

The web scanner database now retains an immutable account-identity hash, exact broker
symbol and dataset generation. Each process must verify that owner before accessing
owned history. Scanner startup requires a binding; failed feed/cycle checks suspend
it. A different account or symbol cannot inherit pending setups, quotes, analytics,
exports or clear permissions across restart. Clear keeps the owner. This is research
scope isolation, not broker authentication or proof of historical provenance.

695 tests pass, including 31 new scope, adoption, migration, API, full-cycle and
multi-process regressions. Web schema is now 3; paper ledger/tracker remain 3.
No strategies or automatic order execution were added.

**Upgrade:** stop every writer and back up coordinated data/logs first. Schema upgrades
make a retained pre-migration SQLite backup. Existing unowned history is preserved,
not silently assigned to whichever account logs in next. Normal startup blocks its
live use. For separate accounts/symbols, use separate installation directories.
Do not delete or clear a database merely to bypass an ownership mismatch.

**Optional legacy adoption:** only after reviewing that installation's old history,
confirming the intended MT5 account and exact symbol, and accepting that old row
provenance cannot be established retrospectively, start the web server explicitly:

```bat
.venv\Scripts\python.exe server.py --adopt-legacy-research-profile
```

If using a different Python environment, use its Python executable instead. The first
fresh account/quote observation adopts an unowned database only when this flag is set;
a non-pruned `scanner_pre_profile_bind_*.db` snapshot must succeed first. An existing
owner can never be reassigned by the flag. After successful one-time adoption, restart
normally without it. The launcher does not enable adoption automatically. Exports and
analytics label adopted legacy history; this does not revalidate old outcomes.

Owned database APIs report HTTP 503 until process verification succeeds and again
after live-state invalidation; invalid signals queries report 400, other failures 500.
Offline unbound library fixtures remain supported and explicitly labeled OFFLINE_UNBOUND,
not live account evidence. Privileged/direct SQLite editors can bypass application
controls; this is not a permissions or malicious-administrator security boundary.

Sparse quote resolution is still not full tick replay or broker fills. Multi-file exports
are not one atomic snapshot, and a later cycle failure need not undo earlier valid DB
writes. Run Windows/MT5 shadow tests for restart/account change, adoption/backup failures,
rollover/DST, stale data, spread spikes and reconnects before strategy enhancements.

## v2.5.24 Web quote provenance and terminal-outcome audit

This maintenance pass hardens the separate web research database. New outcomes use
explicit broker-observed bid/ask timestamps, never mid-only/receipt-time legacy quotes
or MT5 bid bars. BUY boundaries use bid, SELL boundaries ask; future/pre-entry/post-
horizon observations are excluded. In-window evidence is checked before timeout;
stop gaps use the observed price, target estimates the conservative limit boundary.
These are sampled observations, not actual fills or complete tick replay.

Terminal outcomes are immutable, finite/geometry/chronology checks protect resolution,
and final price movement is retained in excursions. Setup dedup is checked inside
SQLite's write transaction. Active database failures invalidate scanner publication;
failed export/clear requests report HTTP errors rather than success.

664 tests pass, including 48 new provenance, migration, resolver, backup, concurrency
and web-integration regressions. No strategy or automatic order-execution enhancement.

**Upgrade:** web scanner.db schema advances 1 -> 2 with a consistent pre-migration
backup; paper ledger/tracker remain 3. Legacy tick rows retain their original timestamps
and are labeled legacy_receipt, not retroactively called broker-observed. Historical
terminal outcomes remain unchanged/unrevalidated. New approved paper-ledger contracts
from earlier maintenance versions are unaffected. Stop all writers and back up
coordinated state; keep the absolute audit binding and use one launcher per directory.

Clear now reserves SQLite writers before making its backup and deleting the backed-up
state. Existing exports are still timestamped files, not a multi-file transaction;
regenerate them after an explicitly authorized clear. Do not clear risk history just
to force signals. Web research database persistent account/symbol ownership is still
not implemented: isolate installation directories per account/symbol and validate
on Windows/MT5 before enhancements or interpreting execution performance.

## v2.5.23 UTC identity and atomic candle revision audit

This maintenance pass prevents equivalent timezone representations from becoming
separate signal/candle identities. New signal IDs use structured UTC/microsecond
identity. A single matching legacy row retains its original ID and references;
ambiguous duplicates or unsafe legacy timestamps fail closed, without silent merging.

Corrected candles now replace OHLCV, derived features and the complete logic set
in one SQLite transaction. Removed evaluations do not linger. Changes enqueue a
candle_revision audit packet with before/after evidence; identical observations are
no-ops. Revisions do not rewrite already-admitted signal plans or trade outcomes.

616 tests pass, including 40 new identity/correction regressions, four independent
processes with timezone aliases, UTC offsets and a DST fold. No strategies or
automatic order execution added. Tests are local/synthetic, not Windows/MT5 certification.

**Compatibility:** use the ID returned by record_signal; make_signal_id generates a
new canonical candidate which may differ from a retained legacy ID. Ledger/tracker
stay schema 3; only nonunique lookup indexes are added. No existing ID is bulk-retagged.
Timestamp identity requires awareness and microsecond resolution or coarser.

**Upgrade:** stop all writers and back up coordinated state/configuration. Preserve
the absolute audit binding; do not mix/downgrade writers. Ambiguous legacy duplicates
need explicit reconciliation against trade/outbox evidence, not deletion of risk
history to force signals. Candle evaluations are a complete replacement set (empty
means remove all), with boolean matches and finite scores in [0,1]. See the audit
report for operational limits before shadow testing or further enhancements.

## v2.5.22 Transactional live admission and immutable trade lineage

This maintenance pass binds live-profile approvals to an explicit broker quote and
rechecks quote/signal freshness inside the SQLite admission transaction, including
after lock waits and slow portfolio evaluation. Session/day boundary crossings
require a re-evaluation instead of opening under an old portfolio snapshot.

Once a signal has opened a paper trade, its persisted decision is no longer
rewritten by later calls to record_signal. Duplicate admission returns no new trade
and preserves the original context/outbox instead of declaring an admitted trade
blocked. Pending signals still support explicit re-decisions with fresh evidence.
NumPy booleans are rejected in ledger numeric fields; quote timestamps must have
microsecond resolution or coarser, matching trade-check watermarks.

576 tests pass, including 39 new regressions with real SQLite write-lock waits,
controlled clocks and concurrent attempts. No strategies or order execution added.
These are local/synthetic tests, not Windows/MT5 broker certification.

**API change:** approved signals in a bound runtime profile require
record_signal(..., live_tick=tick). ledger_live_quote is reserved internal metadata.
Legacy live pending approvals without quote evidence cannot open; explicitly
re-decide from current data. Unbound library calls without quote metadata retain
offline compatibility and must not be treated as validated live approval.

**Upgrade:** no table/schema migration; ledger/tracker remain version 3. Stop all
writers and back up coordinated state/configuration. Keep the absolute audit binding
unchanged. This update prevents new lineage overwrites; it does not reconstruct
historical approvals already overwritten by an older build. Review those against
original audit/outbox evidence. Read DEEP_AUDIT_REPORT_v2.5.22.md before shadow testing.

## v2.5.21 Live candle readiness and research-cache coherence audit

Maintenance only: validate live frames before pattern detection; reject stale,
forming/future, malformed, mislabeled or missing required candle evidence. Fresh
quotes alone no longer imply fresh candle data. Desktop requires all configured
scan/HTF frames; web retains its two-frame minimum and labels partial coverage.
Both live exports include evaluated readiness with explicit nominal close times.

FVG research is cached by its complete OHLCV/index source identity, including old
bar corrections, rather than a 60-cycle timer. Live quote freshness is rechecked
before export, paper admission, alerts and dashboard publication. Ambiguous naive
signal/evaluation timestamps are rejected; aware offsets are normalized to UTC.

537 tests pass, including 40 new synthetic/readiness/integration regressions.
These do not certify Windows/Tk/MT5 or broker fills. No strategies or automatic
order execution were added. Paper ledger and tracker schemas remain 3.

**Policy:** nominal UTC close = bar open + timeframe interval. Maximum age after
that nominal close is two intervals + 30 seconds (D1: three intervals + 30 seconds).
Historical calendar gaps are allowed, not fabricated. This is a conservative gate,
not a broker session calendar; holidays, reopening and DST-shortened daily/weekly
bars can temporarily block a cycle. Do not disable validation to force signals.
Historical/offline analytical APIs remain independent of today's wall clock.

**Upgrade:** stop all old writers; back up coordinated state/configuration and use
one launcher per installation. Keep the v2.5.20 absolute audit binding unchanged.
Files already exported are timestamped snapshots, not perpetually live tickets;
a later error can leave an earlier file on disk while current UI signals are cleared.
See DEEP_AUDIT_REPORT_v2.5.21.md for operational limits and broker validation gates.

## v2.5.20 Durable tracker publication and recovery audit

This maintenance build addresses the confirmed state-to-event/audit loss window.
Tracker transitions and pending publication packets commit in one authoritative
JSON state snapshot. Stable delivery IDs support idempotent audit append, persisted
receipts, and reconciliation. Startup recovery does not require a new broker tick.
Both standard live scanners use the audited sink; standalone callers must explicitly
pass an AuditLogger for audited evidence. Mirror-only mode is labeled separately.

497 tests pass, including 31 new recovery regressions, Linux forced-exit tests,
and independent process writers. These are not Windows/MT5 or power-loss certification.
No strategies or automatic order execution were added.

**Upgrade:** tracker JSON advances from schema 2 to 3 with a `.pre-v2520.bak`
snapshot; paper ledger remains schema 3. Preserve tracker, audit, ledger, risk and
configuration backups together. Audit binding is absolute-path pinned: keep that
path stable after migration. Do not delete receipts/history or mix old/new writers.
Queued events/receipts are not trimmed with the 500-row display history. Legacy
history is not silently backfilled; public snapshots exclude the internal journal.
See DEEP_AUDIT_REPORT_v2.5.20.md for recovery procedure and remaining gates.

## v2.5.19 FVG research accounting and partial-data tracker audit

This maintenance pass validates the legacy FVG research model, separates unknown
returns from resolved expectancy, and rejects ambiguous entry-bar target wins.
It includes the last formation with a complete forward horizon, normalizes session
labels to UTC, preserves research-plan price precision, and validates derived levels.
Missing timeframe data no longer expires tracked zones; explicit coverage metadata
separates retained history from currently observed activity.

466 tests pass, including 26 new regressions, on Linux/synthetic/mock boundaries.
No strategies or order execution were added. Ledger remains schema 3; tracker
remains schema 2. Research report semantics change: NO_TOUCH/EXPIRED r is null,
and expectancy is conditional on resolved outcomes, not a full portfolio return.

**Still unresolved:** a fault-injected state-commit/event-mirror failure confirmed
that tracker transitions are not automatically replayed on retry. This build does
not claim that recovery gap is fixed. See DEEP_AUDIT_REPORT_v2.5.19.md; keep strategy
expansion paused pending durable event recovery and Windows/MT5 validation.

## v2.5.18 Desktop state, tracker, and alert-publication audit

This maintenance pass fixes stale desktop guidance, freshness display, swallowed
GUI refresh/startup errors, mismatched tracker read/write paths, sub-cent FVG
serialization/identity collisions, and premature alert cooldown consumption.
Real detector/export integration also exposed wrong-side support/resistance setups;
these are rejected before scoring/filtering/export. HTF collection no longer writes
candles before the account recheck. No strategies or order execution were added.

440 tests pass, including 43 new tests, on Linux/mock boundaries. The new pipeline
smoke test runs real analytical builders, detectors, tracker, export, and strict
JSON roundtrip on synthetic candles; this is not live broker validation.

**Upgrade:** paper ledger stays schema 3. FVG tracker JSON advances to schema 2,
with exact-price IDs and a pre-migration `.pre-v2518.bak` snapshot for valid legacy
state. Corrupt, inaccessible, incompatible or collapsed-geometry tracker state
fails closed rather than silently resetting. Preserve data/logs/configuration and
run only one live launcher. See DEEP_AUDIT_REPORT_v2.5.18.md before upgrading.

## v2.5.17 Windows startup hotfix

Fixes the reported desktop NameError, paper audit-payload error, and web WATCH
signal-direction error. The displayed banner now uses the actual build version.
Tracker event consumers use the nested events list rather than the event envelope.
The strict BUY/SELL gate remains unchanged; WATCH context never opens paper trades.

Atomic JSON replacement retries Windows errors 5/32/33 for at most 1.55 seconds
before propagating failure; it never deletes the old destination as a workaround.
START.bat and START_SCANNER.bat acquire the same nonblocking runtime lease: run
only one of these live launchers per installation. Lock release follows process
exit/crash; never delete a held lock file to bypass it. Embedded callers and other
research CLIs must coordinate their own writers. Exceptions now include tracebacks;
application/file errors no longer trigger repeated forced MT5 reconnections.

397 tests pass, including 19 new tests and mocked whole-cycle integration paths.
Real Windows/Tk/MT5 execution remains a user-side validation gate. Stop old processes,
back up data/logs, and preserve existing account-owned schema-3 state on upgrade.
No schema migration, strategies, or automatic order execution were added in v2.5.17.
See WINDOWS_STARTUP_HOTFIX_v2.5.17.md for installation and recovery steps.

## v2.5.16 Account-scope and quote-ordering audit

This maintenance build adds persistent paper-ledger account/symbol ownership,
account-owned daily-risk anchors, and transactional quote watermarks. It preserves
broker milliseconds and rejects out-of-order or conflicting observations before
paper state changes. A quote observed after the forward horizon is EXPIRED, not
a retrospective target win. Positive expiry marks cannot offset weekly losses.

The read-only web scanner checks account identity around data collection and
clears live readiness on feed/account failures. Portable exports include a
non-secret account fingerprint. No strategies or order execution were added.

378 tests pass, including 41 new regressions, on Linux with mocked MT5 boundaries.
**Upgrade:** ledger schema is now 3. Back up ledger, audit log, and risk-state files
together. Existing unbound history/anchors require deliberate one-time adoption;
see `DEEP_AUDIT_REPORT_v2.5.16.md`. A bound account mismatch or missing owned risk
anchor fails closed; do not delete state to bypass it. Older builds cannot open
schema 3. Web session pinning is not persistent ownership of the legacy research DB.

## v2.5.15 Recoverable evidence and shared-state audit

This maintenance release commits decision/outcome evidence to a SQLite audit
outbox in the same transaction as paper admission/close. Delivery to JSONL is
idempotent, survives the two tested crash windows, and is reconciled at startup
and during scanning. Alerts wait for a successful outbox flush.

- Crash after admission/before append: replay the committed queued event.
- Crash after complete append/before acknowledgment: reuse the existing delivery ID/hash.
- Missing or changed acknowledged audit records: stop reconciliation, not silent success.
- Stale risk-manager instances reload the shared daily anchor under process locks.
- Relative risk-state reads/writes use one project path; scanner data paths are explicit.
- MFE/MAE peaks cannot decrease through late checks/closes; closed milestones are blocked.
- Contradictory WIN/LOSS/ERROR P&L and ambiguous calendar/state fields are rejected.

337 tests pass, including 29 new tests. These are Linux/mock-MT5 results, not
Windows broker certification or physical power-loss validation.

**Upgrade:** paper-ledger schema is now 2. Existing databases receive a consistent
pre-migration backup. v2.5.14 cannot open a schema-2 ledger; retain and coordinate
ledger/audit/risk-state backups. Existing pre-outbox trades/events are not backfilled.

Configure `ledger_path`, `audit_path`, and `risk_state_path` together per account.
Scanner relative data paths now resolve from the project directory, not the shell's
working directory. Direct API callers must flush `drain_audit_outbox` before treating
a decision as published evidence. Do not rotate/delete an acknowledged audit file
without a defined migration/retention procedure. A malformed partial append blocks
verification and requires forensic recovery; it is not automatically truncated.

See `DEEP_AUDIT_REPORT_v2.5.15.md` for scope, failure modes, and remaining gates.

## v2.5.14 Atomic admission and verified evidence audit

This maintenance release makes paper admission transactional and checks the
final decision in forward-demo evidence. It does not add trading strategies
or automatic order execution.

- Re-evaluates portfolio limits and inserts a paper trade under `BEGIN IMMEDIATE`.
- Binds opens to stored entry/stop/target/lots/risk; old unbound pending signals require re-decision.
- Uses UTC-normalized portfolio timestamps and rejects zero/invalid legacy risk.
- Reports final admission, not just preliminary individual-plan approval.
- Returns only writer-locked, hash-verified audit snapshots; rejects duplicate JSON keys.
- Adds optional calendar coverage metadata bound to exact CSV bytes and reloads the calendar each scan.

The suite contains 308 tests, including simultaneous independent-process
admission and forced-kill admission recovery. Validation was performed on Linux,
not the intended Windows/MT5 broker installation.

For strict calendar gating, configure:

```python
{
    "news_fail_closed_if_unavailable": True,
    "news_require_coverage": True,
    "news_max_source_age_hours": 24,
}
```

Publish `news_calendar.metadata.json` alongside `news_calendar.csv`, containing
`created_utc`, `coverage_start_utc`, `coverage_end_utc` (explicit UTC/offset
ISO timestamps), and `csv_sha256` (SHA-256 of the exact CSV bytes). Coverage
must include the full configured before/after event window. These fields must
come from the authoritative calendar source, not inferred from its last event.
The bundled example is fictional and intentionally stale; it is not production data.
Defaults for strict coverage and missing-source blocking remain `False` for
compatibility. No public calendar fetcher is included.

All scanner writers for one account must share the same ledger and portfolio
policy. A busy/invalid transaction fails the cycle; do not bypass the admission
API with direct SQL. See `DEEP_AUDIT_REPORT_v2.5.14.md` for remaining risks.

## v2.5.13 Quote, approval, and daily-risk integrity audit

This maintenance release hardens paper-exit quote validation, signal identity
binding, news ingestion, audit-log appends, and daily-risk persistence. It does
not add strategies or order execution.

- Rejects crossed, non-finite, stale, and future-dated paper-checker quotes.
- Ignores quotes preceding a paper trade and validates opening time before exits.
- Prevents signal approval reuse across symbols/patterns and honors stored portfolio blocks.
- Validates news CSV headers and timezone-aware timestamps; preserves generator events.
- Exposes `news_fail_closed_if_unavailable` in scanner configuration (default `False`).
- Fails closed on non-finite portfolio totals and corrupted daily-risk state.
- Rolls back the in-memory daily anchor when durable persistence fails.
- Preserves a complete audit record lacking a final newline during append.

The suite contains 275 passing tests, including disposable-process forced-kill
WAL recovery tests. These are Linux validation results, not Windows/MT5 broker
certification. See `DEEP_AUDIT_REPORT_v2.5.13.md` for limitations and release gates.

## v2.5.12 Operational provenance and ingestion audit

Version 2.5.12 continues the pre-enhancement review across trade-radar packet
ingestion, audit logging, paper-ledger migration, drift monitoring, and
portable export provenance. It adds:

- consumer-boundary validation for radar candle frames and analytical packets
- explicit rejection of unknown directions and nested non-finite values
- cross-process locking for audit hash-chain appends
- consistent pre-migration backups for existing paper ledgers
- recent-versus-baseline drift statistics
- non-secret broker/server identity and per-timeframe candle cutoffs in exports

The complete suite now contains 250 passing tests. See
`CHANGELOG_v2.5.12.md` and `DEEP_AUDIT_REPORT_v2.5.12.md`.

## v2.5.11 Radar geometry and candle-input audit

Version 2.5.11 continues the pre-enhancement review across opportunity
targeting, watchlist ranking, candle confirmation, and live price precision.
It corrects:

- breakout scenarios using an opposing zone behind the entry as a target
- wrong-side targets receiving positive reward/risk through absolute values
- a candle blocker from one setup leaking into unrelated radar candidates
- malformed candidate direction, price, readiness, stop, or target values
- rounded trigger values colliding in candidate identifiers
- malformed, naive, duplicate, or unordered candle frames entering the matrix
- unknown candle-gate directions silently becoming sell directions
- invalid radar limits, timeframe lists, and current-price inputs
- rank-limited disappearance being reported as proven invalidation
- live lifecycle market price being rounded to two decimals

The complete suite now contains 242 passing tests. See
`CHANGELOG_v2.5.11.md` and `DEEP_AUDIT_REPORT_v2.5.11.md`.

## v2.5.10 Market-context and signal-precision audit

Version 2.5.10 continues the pre-enhancement review across release-readiness,
gold context, and signal-level precision. It corrects:

- invalid or missing spread/ATR inputs passing the readiness cost gate
- missing session, volatility, and higher-timeframe evidence being treated as
  permissive context
- empty higher-timeframe evidence being labelled mixed instead of unknown
- malformed OHLC and non-finite technical closes entering context calculations
- invalid higher-timeframe direction values silently becoming short
- invalid macro percentiles, ratios, and correlations influencing gold context
- invalid freshness windows producing undefined stale-data behavior
- entry, stop, and target prices being rounded to two decimals inside signal
  constructors, dynamic level adjustment, and the live API

The complete suite now contains 231 passing tests. See
`CHANGELOG_v2.5.10.md` and `DEEP_AUDIT_REPORT_v2.5.10.md`.

## v2.5.9 Export and paper-ledger boundary audit

Version 2.5.9 continues the pre-enhancement review across AI-readable exports
and every paper-ledger write boundary. It corrects:

- naive, duplicate, unordered, empty, or malformed candle frames entering
  closed-candle exports
- export price levels being rounded to two decimals
- signal timeframe groups disagreeing with the signal itself
- naive signal timestamps, non-finite levels, invalid geometry, and key levels
  entering exports
- malformed symbols, signal confidence, timestamps, geometry, or context
  entering the paper ledger
- non-boolean persisted approval decisions
- invalid plan volume, risk, and directional geometry opening paper trades
- non-finite check prices or excursions mutating trades
- unsupported close states and non-finite close values
- expired/error rows entering paper-ledger performance summaries

The complete suite now contains 219 passing tests. See
`CHANGELOG_v2.5.9.md` and `DEEP_AUDIT_REPORT_v2.5.9.md`.

## v2.5.8 Evidence-report and malformed-data audit

Version 2.5.8 continues the pre-enhancement review across candle inputs,
research exports, drift statistics, and forward-demo acceptance evidence. It
corrects:

- malformed or non-finite candles producing negative wicks and false patterns
- NaN/Infinity being written as non-standard JSON in atomic exports
- drift monitoring counting expired and error rows as completed outcomes
- malformed drift thresholds and non-finite aggregate statistics
- forward-demo reports parsing audit rows without verifying their hash chain
- blocked signals being allowed to contribute profitable outcome rows
- completion rate dividing by all signals instead of approved signals
- invalid direct acceptance-gate configuration
- non-finite candle volume entering the paper ledger

The complete suite now contains 212 passing tests. See
`CHANGELOG_v2.5.8.md` and `DEEP_AUDIT_REPORT_v2.5.8.md`.

## v2.5.7 Operational integrity and recovery audit

Version 2.5.7 continues the pre-enhancement review across audit durability,
news-source availability, runtime health, live paper-trade checks, and ledger
schema compatibility. It corrects:

- audit records detecting individual edits but not deletion or reordering
- separate logger instances forking the in-process audit chain
- missing news files being reported as “no blocking event” without availability
- no configurable fail-closed behavior when the calendar source is unavailable
- invalid health thresholds and cycle durations being treated as healthy
- malformed checker expiry policy
- invalid/non-finite stored trade geometry propagating into MFE, MAE, or P&L
- future paper-trade open timestamps bypassing expiry logic
- newer incompatible paper-ledger schemas being opened and migrated

The complete suite now contains 204 passing tests. See
`CHANGELOG_v2.5.7.md` and `DEEP_AUDIT_REPORT_v2.5.7.md`.

## v2.5.6 Lifecycle, portfolio, and ledger-state audit

Version 2.5.6 continues the pre-enhancement audit across signal freshness,
portfolio limits, paper-trade state transitions, audit lineage, and economic
calendar inputs. It corrects:

- future-dated and missing signal timestamps being treated as age zero
- unknown timeframes silently inheriting an M1 freshness window
- string lifecycle thresholds failing after partial numeric validation
- malformed portfolio limits and incoming plan risk percentages
- legacy open/closed trades with missing risk silently reducing portfolio risk
- non-finite news windows and invalid evaluation timestamps
- audit payloads overriding event type, rule version, or event time
- non-standard NaN values entering JSONL audit records
- repeated paper-trade opens returning an existing trade as if newly opened
- checks mutating closed trades and repeated closes rewriting final outcomes
- repeated signal decisions remaining stale because of `INSERT OR IGNORE`
- unlocked ledger reads during concurrent scanner/checker writes

The complete suite now contains 196 passing tests. See
`CHANGELOG_v2.5.6.md` and `DEEP_AUDIT_REPORT_v2.5.6.md`.

## v2.5.5 Calibration, snapshot, and broker-spec audit

Version 2.5.5 continues the pre-enhancement audit across calibration,
data-quality snapshots, walk-forward configuration, event-backtest inputs, and
broker risk specifications. It corrects:

- non-finite calibration predictions silently mapping to the lowest bin
- out-of-range training confidence being omitted while still counted as
  support
- invalid hierarchical calibration sample thresholds
- NaN/Infinity OHLC rows passing data-quality checks
- empty datasets being considered usable
- snapshot manifest timeframe/schema mismatch and path traversal
- fractional or boolean chronological fold sizes
- invalid/duplicate walk-forward confidence candidates and zero declared
  trials
- fractional and non-finite event-backtest configuration
- invalid risk configuration surviving until plan generation
- non-finite broker point, stops-level, or volume-limit fields bypassing checks
- spread moving executable entry beyond the target without rejection

The complete suite now contains 188 passing tests. See
`CHANGELOG_v2.5.5.md` and `DEEP_AUDIT_REPORT_v2.5.5.md`.

## v2.5.4 Qualification, level-integrity, and fill audit

Version 2.5.4 completes another pre-enhancement review of the filter, trade
qualification, scoring, quote-state, and event-backtest paths. It corrects:

- a heuristic directional score being labelled as a win probability
- wrong-side or neutral price geometry reporting a positive R:R
- the configured deduplication window being ignored in favor of 15 minutes
- naive/mixed-timezone deduplication buckets
- H1 ATR overwriting structural M1/M5/M15 stops and targets
- non-finite or negative slippage/cost inputs being silently neutralized
- malformed calibration sample counts causing misleading behavior or errors
- target limit fills being worsened by exit spread/slippage in bar backtests
- reversed replay horizons being accepted as empty observations
- mid-price precision still being rounded in shared API state

The complete suite now contains 179 passing tests. See
`CHANGELOG_v2.5.4.md` and `DEEP_AUDIT_REPORT_v2.5.4.md`.

## v2.5.3 Historical-integrity and detector audit

Version 2.5.3 completes another pre-enhancement audit focused on detector
freshness, historical-time integrity and persistence boundaries. It corrects:

- old candle patterns being reissued at the latest price and timestamp
- session, killzone, weekday and composite scoring using the host wall clock
  during historical scans
- Asian and London ranges mixing bars from multiple prior days
- Asian-range fade selecting the smallest candles instead of the actual UTC
  session
- sparse embedded history being presented as a fabricated 50% win rate
- historical simulations using the current bar's ATR for old trades
- reversed bull/bear counts and confidence bonuses in momentum-shift labels
- directional percentages not summing to 100
- MT5 bar misses preventing valid live-tick fallback resolution
- invalid setup geometry and crossed/non-finite ticks entering persistence
- residual execution-like killzone wording bypassing normal risk gates

The complete suite now contains 171 passing tests. See
`CHANGELOG_v2.5.3.md` and `DEEP_AUDIT_REPORT_v2.5.3.md`.

## v2.5.2 Deep pre-enhancement integrity audit

Version 2.5.2 completes a second, deeper audit of the legacy backtest,
outcome-resolution, volume-signal and API paths. It corrects:

- expired backtest observations being counted as completed trades and P&L
- permanent signal deduplication suppressing valid recurring setups
- zero-based holding-period counts on first-bar exits
- an absolute ATR threshold that made regime labels depend on price scale
- undefined profit factor being reported as an extreme finite number
- long/short tick outcomes being resolved from mid-price instead of bid/ask
- final boundary-bar/tick MFE and MAE being omitted
- tick-resolution duration recording the whole batch instead of exit position
- a hidden VWAP calculation error that silently disabled VWAP signals
- backtest helpers failing to import when MetaTrader 5 was unavailable
- quote precision being rounded away in the state API
- generic position-size estimates lacking explicit broker-model warnings
- unconditional “take trade/full size” wording in confluence output
- silent scan, resolver and malformed-confluence failures

The complete suite now contains 163 passing tests. See
`CHANGELOG_v2.5.2.md` and `DEEP_AUDIT_REPORT_v2.5.2.md`.

## v2.5.1 Pre-enhancement audit and bugfix release

Version 2.5.1 is a stabilization release completed before further strategy
enhancements. The audit corrected:

- win-rate dilution caused by counting censored records in the denominator
- calibration reports scoring conservative lower bounds instead of point
  probability forecasts
- sparse calibration silently releasing signals from a prior-only 50% estimate
- impossible take-profit fills degraded below/above the limit by slippage
- missing OHLC, timezone, spread, configuration and fold-boundary validation
- textual `"False"` outcomes being interpreted as wins
- stale, crossed or invalid MT5 quotes being treated as healthy
- final trade MFE/MAE not being persisted on close
- mixed-timezone signal-age calculations stripping timezone information
- non-finite lifecycle prices passing through classification
- broker stop-distance checks using mid price instead of executable entry
- naive portfolio timestamps and silent scanner database-write failures
- invalid news windows and statistical helper parameters

The complete suite now contains 152 passing tests. See
`CHANGELOG_v2.5.1.md` and `DEEP_AUDIT_REPORT_v2.5.1.md`.

## v2.5 Tick replay, nested validation, and contextual calibration

Version 2.5.0 adds another layer of research and broker realism:

- incomplete end-of-data holding periods are censored rather than reported as
  shortened time exits
- walk-forward threshold selection uses a nested validation segment inside
  each training fold
- selection lower bounds are adjusted for the declared number of attempted
  variants, not only the displayed winner
- test trades receive a post-test outcome tail without allowing those later
  bars to generate test decisions
- out-of-sample probability reports now include Brier score, log loss,
  expected calibration error, and reliability-bin details
- calibration specializes by playbook and timeframe when at least 30 outcomes
  exist, otherwise it explicitly backs off to the global model
- simultaneous calibrated candidates can be ranked by transaction-cost-
  adjusted expected R instead of raw detector confidence
- native bid/ask tick replay resolves stop/target order from actual quote
  sequence and includes a reproducible command-line runner
- MT5 tick-history retrieval uses UTC and millisecond time
- trade release checks now include feed freshness, closed-bar state,
  signal freshness, cost relative to stop risk, and calibration sample support
- risk sizing includes half-spread in stop risk and enforces broker tick grid,
  minimum stop distance, volume limit, and spread-to-stop constraints

The expanded suite contains 140 passing tests. See `CHANGELOG_v2.5.0.md`,
`DEEP_ANALYSIS_REPORT_v2.5.0.md`, and `TRADE_LOGIC_RESEARCH_v2.5.0.md`.

## v2.4 Research accuracy and detailed trade qualification

Version 2.4.0 corrects several subtle sources of optimistic or unstable
research results:

- walk-forward test folds retain past-only warm-up history and can evaluate a
  last-training-bar decision at the first test-bar open
- research runs default to structural SL/TP levels rather than silently moving
  invalidation and target levels with a next-bar fill
- backtests accept per-bar spreads, expose MAE/MFE and explicit same-bar
  ambiguity policies, and use conservative calibration lower bounds by default
- threshold selection uses a one-standard-error lower-bound score with a
  minimum 20-trade sample, while sparse-fold fallback is reported explicitly
- empirical calibration exposes sample size and a 90% Wilson interval
- the new `trade_logic.py` gate separates evidence strength from win
  probability and computes cost-adjusted breakeven probability and expected R
- the live advisory scanner records and enforces hard market-quality vetoes,
  while keeping uncalibrated expected value in research-only status
- MT5 quotes retain broker precision and explicit UTC timestamps
- data-quality checks separate scheduled weekend closure from missing history
- London/New York sessions and open windows are DST-aware
- breakout and liquidity-sweep playbooks require meaningful ATR penetration
  and, for breakouts, decisive close location
- DXY and real-yield moves affect directional macro context only when a
  supplied rolling gold correlation is material; fixed inverse assumptions
  are no longer hard-coded

The expanded suite contains 128 passing tests. See `CHANGELOG_v2.4.0.md`,
`DEEP_ANALYSIS_REPORT_v2.4.0.md`, and `TRADE_LOGIC_RESEARCH_v2.4.0.md`.

## v2.3 Reproducibility, lifecycle control, and forward-evidence gates

Version 2.3.0 closes several remaining operational and research-governance gaps:

- long backtests can be cancelled cooperatively from the Backtest page or API
- scanner reconnect waits and background exports respond to shutdown requests
- SQLite records a schema version, rejects newer incompatible schemas, creates
  collision-resistant backup names, and retains a bounded backup set
- all live JSON packet writers use the shared durable atomic-write helper
- recoverable persistence failures produce rate-limited warnings instead of
  disappearing silently
- backtest, AI-export, and forward-demo reports include build identity,
  configuration details, and deterministic SHA-256 configuration fingerprints
- audit records default to the current build rule version and are flushed to
  durable storage
- forward-demo reporting validates hashes and numeric outcomes, detects
  duplicates, reports Wilson and deterministic bootstrap intervals, calculates
  drawdown and profit concentration, and evaluates preregistered acceptance
  gates

The expanded suite contains 115 passing tests. See `CHANGELOG_v2.3.0.md`,
`DEEP_ANALYSIS_REPORT_v2.3.0.md`, and `DEMO_VALIDATION.md`.

## v2.2 Integrity, reproducibility, and offline hardening

Version 2.2.0 corrects expired-outcome statistics, adds win-rate confidence
intervals and sample gates, makes Monte Carlo results reproducible, strengthens
SQLite and atomic persistence, backs up the database before a complete clear,
limits request bodies, adds a Content Security Policy, escapes dynamic browser
content, and bundles Chart.js locally for offline operation. The full suite now
contains 106 passing tests. See `CHANGELOG_v2.2.0.md` and
`DEEP_ANALYSIS_REPORT_v2.2.0.md`.

## v2.1 Operational hardening

Version 2.1.0 strengthens the whole application without changing its
research-only trading scope:

- project-local runtime paths work from shortcuts, services, and IDEs even
  when their working directory is not the installation folder
- cross-origin writes are blocked by default
- LAN writes require `XAUUSD_API_TOKEN` through the `X-XAUUSD-Token` header
- CORS is off by default and accepts only the explicit
  `XAUUSD_CORS_ORIGINS` allow-list
- API responses include no-cache, anti-sniffing, framing, referrer, and
  browser-permission safety headers
- clearing the research database requires an explicit confirmation payload
- signal-history requests validate timeframes and cap results at 1,000 rows
- browser alerts render user notes as text rather than executable HTML
- the system-status endpoint publishes the active HTTP-safety posture
- five new regression tests cover path independence, atomic persistence,
  origin checks, remote-write tokens, and destructive-action safeguards

The normal localhost launch requires no token. If `XAUUSD_HOST` is changed to
a LAN address, define a strong `XAUUSD_API_TOKEN` before permitting any remote
write workflow.

## v2.0 XAUUSD Studio

Version 2.0.1 includes the integrated professional XAUUSD-only charting
workspace plus a repaired Windows installer that safely rebuilds incomplete
private environments without upgrading pip in place.

Version 2.0.0 introduced the charting workspace
powered by the same validated MT5 candles as Super Agent.

- open it from the **Open XAUUSD Studio** button in the main dashboard
- run `OPEN_XAUUSD_STUDIO.bat` for a desktop-style app window
- use 1, 2, or 4 charts across M1 through W1
- add indicators, drawings, Fibonacci levels, alerts, replay, and templates
- export candles to CSV or save the active chart as PNG
- open the existing Strategy Tester directly from the Studio toolbar

See `XAUUSD_STUDIO_GUIDE.md` for operating instructions.

## v1.1 Adaptive Momentum, Liquidity and Price-Delivery Upgrade

The preserved v1.1 analytics deepen the three analysis families requested
most often:

### Moving Averages and RSI

- HMA21 and HMA55 directional layer
- broker tick-volume-weighted VWMA20
- KAMA10 adaptive trend reference
- trend-efficiency ratio
- HMA slope and price-to-VWMA ATR distance
- EMA21 slope acceleration
- ribbon squeeze-release detection
- RSI14 trailing percentile and z-score
- RSI impulse-up, impulse-down, balanced and exhaustion-risk phases
- new Adaptive HMA/VWMA Pullback and Ribbon Squeeze Release radar families

### SMC and price action

- confirmed equal-high/equal-low liquidity shelves
- resting, swept and swept-reclaimed shelf state
- current dealing range with premium, discount and equilibrium zones
- closed-candle buy-side and sell-side liquidity raids
- London, New York and Asia session high/low/midpoint maps
- liquidity-raid reclaim radar family with structural conflict blockers

### Fibonacci and FVG

- swing-anchored tick-volume VWAP with one-standard-deviation bands
- approximate 200-bar tick-volume profile
- point of control and 70% value area
- OTE touch, acceptance, rejection and failed-reaction state
- anchored VWAP proximity and confirmed Fib-reaction scoring
- new Anchored VWAP + OTE Reaction radar family

All additions remain closed-candle, deterministic and research-only.

## v1.0 Advanced Research Command Center

Version 1.0.0 adapts the BTC reference application's reusable research
capabilities to XAUUSD without importing Bitcoin-only funding, liquidation,
exchange, CME-gap, or ETF assumptions.

New capabilities:

- eight closed-candle timeframes: M1, M5, M15, M30, H1, H4, D1, and W1
- weighted all-timeframe candle matrix and alert confirmation gate
- active-swing, 50-bar, and 200-bar Fibonacci ensemble
- OTE, golden-pocket, extension, premium/discount, and time-symmetry maps
- FVG, IFVG, balanced-price-range, nested/stacked-gap, and liquidity-void maps
- buy-side/sell-side liquidity pools, sweep/reclaim, and displacement events
- persistent FVG zone IDs, transition-only lifecycle history, and expiry
- point-in-time FVG touch/reaction research with stop-first ambiguity handling
- confirmed SMC swings, HH/HL/LH/LL, BOS/CHOCH, order blocks, breakers, and
  inducement references
- EMA 8/13/21/34/50/100/200 and SMA 20/50/200 ribbon analysis
- RSI 7/14/21 regimes, centerline events, divergence, and failure swings
- advanced candidate radar with grades, workflow stages, R:R, checklists,
  clustering, and timeframe heatmap
- standalone `/radar` command center and packet APIs
- complete evidence-only AI TXT export with 100 closed candles per timeframe
- optional verified gold context for DXY, yields, futures activity, COT, and
  options data, with strict future/stale-row rejection

The BTC application's crypto-only features were translated into a gold-native
optional context layer rather than copied literally. MT5 remains authoritative
for price, spread, geometry, and broker constraints.

## v0.9 Decision-Quality Radar

Version 0.9.0 upgrades the Opportunity Radar from scenario discovery to a
transparent **decision-quality workflow**:

- UTC session context with explicit rollover avoidance
- point-in-time ATR regime and percentile
- weighted M5/M15/H1/H4 EMA20/EMA50 directional consensus
- release-readiness gates for state, score, reward/risk, spread-to-ATR,
  session, volatility, and higher-timeframe conflict
- visible `RELEASE CANDIDATE`, `WAIT`, or `BLOCKED` status with exact blockers
- A/B/C decision grades, “why now”, “wait for”, and “avoid if” explanations
- priority-enriched state-change events
- dashboard filters for all, triggered, and release-ready scenarios
- current-snapshot CSV export at `/api/opportunities/export.csv`
- machine-readable counts at `/api/opportunities/summary`

The release-readiness label is a research gate, not an instruction to trade.
Automatic execution remains disabled. Session windows are static UTC
approximations; broker daylight-saving schedules and holidays can differ.

## v0.8 Opportunity Radar

Version 0.8.0 adds a closed-candle **Upcoming Trade Radar**. It prepares both
rejection and breakout/retest scenarios around clustered support and resistance
zones instead of presenting an unconfirmed forecast as a live trade.

Each radar card includes:

- `WATCHING`, `ARMED`, `TRIGGERED`, or `RETEST PENDING` state
- level zone, strength, touch count, freshness, and source confluence
- trigger, preferred entry zone, invalidation, target, and estimated R:R
- distance in price and ATR plus estimated candles-to-zone
- EMA100 value, slope, side, and ATR-normalized distance
- normalized broker tick-volume ratio, z-score, percentile, and activity label
- qualitative breakout likelihood and transparent score components
- an explicit reminder that news, spread, freshness, and portfolio gates remain
  authoritative

Precise breakout percentages are intentionally not shown until a point-in-time,
walk-forward dataset demonstrates acceptable calibration. Tick volume is used
only as relative activity from the connected broker feed.

## v0.7 dashboard and observability upgrade

- cleaner, more readable and responsive web command center
- System Readiness panel for feed health, data age, timeframe readiness, and
  scan-cycle latency
- machine-readable `/api/system/status` endpoint
- live scanner freshness and performance telemetry
- local font stack, visible keyboard focus, and reduced-motion support

Run `python server.py`, then open `http://localhost:5000`. The web interface is
still research-only and does not enable automatic execution.

### Real-time opportunity lifecycle

The live dashboard excludes a directional setup when:

- its stop or target has already been crossed
- it is older than the allowed closed-bar lifetime
- price has moved too far against the original thesis
- entering from the current bid/ask leaves less than 1.25 live R:R
- a flip/retest level is no longer being tested by the latest closed candle

Visible trade cards are labelled **ENTER NOW**, **ACTIVE**, or **WAIT RETEST**.
Historical outcomes remain available in the ledger and backtest views, while
expired opportunities are no longer presented as live trades.

## v0.6.3 Windows/dashboard fixes

- corrected Python runtime detection and virtual-environment setup
- fixed the Tkinter dashboard card layout conflict
- minimal mode remains available with `--no-dashboard`

## v0.6 expanded candle studies

The ledger now evaluates **40 candle rules on every closed candle**. New rules
include Long-Legged and Four-Price Doji, Belt Hold, Harami, Harami Cross,
Kicking, Three Inside, Three Outside, and Rising/Falling Three Methods.

Four additional candidate studies are included:

- Japanese Heikin-Ashi trend transition
- Japanese Ichimoku Kumo breakout with Tenkan/Kijun confirmation
- Japanese Three-Line Break reversal
- simplified Chinese ChanLun-inspired confirmed-fractal overlap-zone breakout

These four strategy studies are **experimental and disabled by default**. They
were added for controlled research, not labelled as guaranteed winning
systems. Enable them only for backtesting or demo observation:

```bash
python research_backtest.py broker_xauusd.csv --timeframe H1 \
  --include-experimental

python scanner.py --enable-asian-studies
```

All experimental signals still pass through higher-timeframe, regime, news,
voting, risk, portfolio, drift, ledger, and paper-trade checks. Read
`CANDLE_KNOWLEDGE.md` before enabling them.

## v0.5 validated playbooks and portfolio risk

Five explicit, separately identifiable playbooks are now built in:

1. `PB:TREND_PULLBACK_*` — EMA20/50/200 alignment, ADX trend strength,
   pullback, and confirming recovery/rejection
2. `PB:DONCHIAN_BREAKOUT_*` — 20-bar breakout with range expansion and volume
3. `PB:RANGE_REVERSION_*` — low-ADX range edge rejection with a midpoint target
4. `PB:LIQUIDITY_SWEEP_*` — prior-range sweep and close back inside
5. `PB:BREAKOUT_RETEST_*` — confirmed break followed by a successful retest

Every playbook uses closed candles, creates explicit stop/target geometry, and
passes through the same HTF, regime, news, voting, drift, sizing, portfolio,
ledger, and paper-checker controls. Playbook names are stored separately so
their forward performance can be measured and quarantined independently.

Account-level defaults now block new paper trades when:

- total open risk would exceed 1%
- two trades are already open
- weekly result reaches -4%
- three consecutive losses trigger the two-hour cooldown
- two trades have already been taken in the current UTC session
- the individual 0.5%-risk plan, daily 2% limit, spread, grade, geometry, or
  minimum-lot checks fail

These limits reduce the size and frequency of losses; they cannot eliminate
losing trades. Do not increase risk to recover a loss, and do not use
martingale, grids, or averaging down.

## v0.4 built-in records, checker, and candle intelligence

- SQLite ledger at `data/super_agent.db`
- exactly-once storage of every newly observed closed candle on configured
  scan and higher timeframes
- 40 candle rules evaluated and stored for every candle, including failed
  rules and their measured reasons
- permanent signal records with filter context and risk-plan decisions
- automatic paper-trade creation for approved signals
- continuous bid/ask checker for stop, target, expiry, MFE, and MAE
- one-time +1R break-even and +2R partial-exit eligibility events
- independent strategy-family voting to avoid correlated confirmation counts
- paper-performance drift quarantine after a configurable minimum sample
- tick-feed, cycle-latency, candle, and repeated-error health monitoring

Inspect the built-in records:

```bash
python ledger_cli.py summary
python ledger_cli.py open
python ledger_cli.py recent-candles --limit 50
python ledger_cli.py matches --limit 100
```

Supported audited candle rules include Doji, Spinning Top, both Marubozu
directions, Dragonfly/Gravestone Doji, Hammer, Hanging Man, Shooting Star,
Inverted Hammer, bullish/bearish Pin Bars, both Engulfing directions, Inside
and Outside Bars, Piercing Line, Dark Cloud Cover, Tweezer Top/Bottom,
Morning/Evening Star, Three White Soldiers/Black Crows, Long-Legged/Four-Price
Doji, Belt Hold, Harami/Harami Cross, Kicking, Three Inside/Outside, and
Rising/Falling Three Methods.

## v0.3 accuracy and reliability upgrades

- true point-in-time multi-timeframe research engine
- H1/H4 candles hidden until their actual close time
- live MT5 scanner now excludes the currently-forming candle by default
- validated and hashed broker-data snapshots
- duplicate, missing-interval, invalid-OHLC, and timezone diagnostics
- deterministic USD high-impact news safety gate
- market-regime strategy routing instead of running every strategy everywhere
- the same signal filter, regime router, and news gate are available to live
  scanning and historical research
- eighteen automated tests, including timeframe look-ahead protection

## v0.2 validation and safety upgrades

- chronological event backtester with signal-at-close and next-bar-open entry
- configurable spread, slippage, commission, gap handling, and conservative
  stop-first treatment when SL and TP touch in the same bar
- walk-forward parameter selection using past-only training windows
- empirical confidence calibration fitted only on completed earlier trades
- modular detector registry separating stable and experimental strategies
- persistent start-of-day equity circuit breaker across restarts
- append-only JSONL audit trail with rule version and decision lineage
- forward-demo reporting by direction and volatility regime
- automated tests for timing, costs, ambiguous bars, calibration, sizing, and
  persistent loss limits

## Selected foundation

- v4 scanner orchestration and dashboard
- v4 HTF bias, regime, session, confidence, ranking, and dedup filters
- broker-aware risk sizing inspired by the IF-micro branch, rewritten to use
  MT5's actual tick value and volume constraints
- strict BUY/SELL geometry, minimum R:R, spread, grade, and daily-equity gates

The large v18 LLM terminal is not in the execution path. LLM output can be
useful as commentary, but it must not create entries, stops, targets, or
position sizes. Keep deterministic calculations authoritative.

## Important limitations

- The included historical results are not proof of future profitability.
- The v4 filter report is a retrospective simulation on only 100 labelled
  trades and uses known regime information. It is not an out-of-sample test.
- Saved backtests do not establish realistic spread, slippage, latency, news
  gaps, or broker execution.
- The daily equity anchor is persisted locally, but it remains an advisory
  scanner control rather than a broker-side hard limit.
- Gold contract specifications differ by broker, so sizing is blocked when
  MT5 does not provide valid tick-value and volume fields.

## Install and validate

Use Windows with MetaTrader 5 installed:

Recommended Windows setup:

```bat
SETUP_WINDOWS.bat
START_SCANNER.bat
```

The setup script creates a private `.venv`, installs the MetaTrader5 module and
all other requirements, and verifies the import before starting.

Manual setup:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m unittest discover -s tests -v
python scanner.py --mingrade B --risk-pct 0.50 --max-daily-loss-pct 2
```

The scanner now requires at least two independent evidence groups by default.
Change this research setting with `--min-vote-groups`, but do not lower it
without repeating walk-forward and demo validation.

Portfolio limits can be made stricter through:

```bash
python scanner.py --risk-pct 0.25 --max-open-risk-pct 0.50 \
  --max-weekly-loss-pct 3 --max-consecutive-losses 2 \
  --max-trades-per-session 1 --max-open-trades 1
```

The old `backtest.py` remains only for compatibility. Use the new engine:

```bash
python research_backtest.py broker_xauusd.csv --timeframe M15 \
  --spread 0.30 --slippage 0.05 --commission 0

python research_backtest.py broker_xauusd.csv --timeframe M15 \
  --walk-forward --train-bars 5000 --test-bars 1000
```

For a point-in-time multi-timeframe test:

```bash
python research_backtest.py m15.csv --timeframe M15 \
  --frame H1=h1.csv --frame H4=h4.csv \
  --news-calendar data/news_calendar.csv \
  --spread 0.30 --slippage 0.05
```

Copy `data/news_calendar.example.csv` to `data/news_calendar.csv` and populate
it from a trusted economic-calendar source. Times must be UTC. If the file is
missing, the scanner continues with an empty calendar and therefore provides
no news protection.

Start with a demo account and paper alerts for at least 4–8 weeks. Never enable
live execution until walk-forward and forward-demo results include costs.

## Recommended validation sequence

1. Freeze strategy rules and parameters before testing.
2. Export several years of broker-specific XAUUSD data.
3. Use chronological train/validation/test splits; never shuffle time series.
4. Recompute signals bar-by-bar using only data available at that timestamp.
5. Model spread, commission, slippage, rejected orders, and news gaps.
6. Run walk-forward tests across trending, ranging, and high-volatility periods.
7. Report trade count, expectancy, profit factor, max drawdown, Sharpe/Sortino,
   exposure, turnover, and results by year/session/direction.
8. Paper trade unchanged rules; compare expected vs actual fills and drift.
9. If promoted to live, begin at the broker minimum and enforce a kill switch.

## Remaining refactor

`detectors.py` now exposes independent detector groups, but the legacy
implementations remain in the `patterns/` package for compatibility. Move each group
into its own module gradually, keeping output-parity tests at every step.