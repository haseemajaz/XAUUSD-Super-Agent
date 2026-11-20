# Deep audit — v2.5.61

## Baseline and scope
Restored the delivered v2.5.60 ZIP because the working directory was unavailable. Archive SHA-256 `8f60a89fa847ada7c891d81364a7cac67cb179a256ff4d6db930158a7665d588`, CRC, exact ZIP membership and all 406 manifest payload hashes were verified before copying the baseline. This pass audits strategy_voter.py and its scanner configuration boundary, not an older source tree.

The ordinary live filter already excludes many malformed candidates and normally emits positive confidence. The direct voter reproductions below do not prove that raw NaN/zero/unknown-category values reached an actual broker-connected scan. Direct callable integrity and early scanner configuration are nevertheless required boundaries. This release is not certification that all bugs are removed or that the software is profitable.

## Reproduced defects
| Reproduction on v2.5.60 | Consequence | Correction |
| --- | --- | --- |
| SMC BUY 90 plus VOLUME BUY 0, quorum 2 | BUY emitted with two groups, despite only one positive group | Zero evidence is excluded from maps/counts |
| SMC BUY 90 plus VOLUME BUY NaN | NaN fell through max(0, NaN) to a stored zero that still satisfied quorum | Invalid confidence rejected before aggregation |
| Confidence far above 100 or unsupported categories | Invalid numerical/category evidence could influence confirmation | Percentage/category contracts enforced |
| min_groups 0, bool, float or NaN | Quorum bypass, inconsistent comparisons or silent acceptance | Genuine positive integer validation |
| Invalid scanner min_vote_groups | Reached runtime voter rather than fail before resource constructors | Constructor-level validation |
| Single-side confidence 1e-10, quorum 1 | Score about 0.0014 rather than normalized margin 1 | Divide by actual positive checked total, without 1e-9 floor |
| Positive exact BUY/SELL tie | WAIT but diagnostics arbitrarily counted SELL as preferred | Explicit balanced-evidence WAIT with no preferred-side count |

## Input contract
The voter consumes a results dictionary keyed by supported timeframe names and list/tuple candidate sequences. Directional candidates must provide BUY/SELL signal text, a known ptype.value category and finite real-scalar confidence in 0–100. Numeric text remains intentionally normalized; booleans, arrays, temporal and complex scalars are rejected. Positive confidence that cannot produce a representable positive weighted strength is refused rather than counted as zero.

The pre-existing lightweight signal protocol is retained, including original tests using SimpleNamespace objects. If timeframe is supplied, it must match the containing group. If direction is supplied, it must be the model Direction enum and agree with the signal. If any entry/stop/target price field is supplied, all three must be present and validate directional geometry and finite R:R. These optional-field checks prevent supplied evidence contradicting the decision; absent fields are not fabricated or certified. Timestamp freshness, source-candle identity, OHLC finality, symbol/account binding and full trade qualification remain upstream/downstream responsibilities.

WATCH contexts remain excluded without requiring executable levels or confidence/category fields. Supplied timeframe/direction cannot contradict their WATCH side. Malformed directional candidates fail the call explicitly rather than publishing a partial-prefix result. There is no persistent voter state and caller fields are not mutated.

## Algorithm and compatibility
Mappings and weights are unchanged: STRUCTURE/MACRO 1.4, MOMENTUM/VOLUME 1.0, CANDLE/LEVELS 0.8, SESSION 0.5. The strongest positive confidence-derived strength is retained per category per side across all frames. Zero evidence does not occupy a slot. Unknown categories no longer receive an OTHER fallback.

Checked finite sums form BUY/SELL totals. No positive total yields WAIT, margin 0, no conflict and zero agreeing groups. Positive exact ties yield WAIT, margin 0, conflict true and zero preferred-side agreeing groups; both category maps remain visible. Otherwise the winning side's positive category count must reach the validated quorum and opposing strength must remain below winning*0.65. The directional margin is (winning-losing)/(buy+sell), preserving scale for representable totals. Tiny positive strengths that underflow are rejected; no calibrated probability, p-value or empirical independence model is introduced.

No new per-group minimum confidence was introduced: a representable positive group can count even if small. A meaningful production strength threshold needs an explicit policy and validation; normal live filtering still supplies its existing confidence floor.

VoteResult retains its eight fields and JSON-compatible plain dictionary evidence. It is a frozen dataclass, not a deeply immutable nested mapping; consumers can still mutate returned group dictionaries. No deep-immutability claim is made. Reason text changes to positive distinct evidence groups and explicitly identifies the score as a margin, not a win probability. External consumers should not parse old reason strings and should recognize the new exact-tie diagnostic count.

Scanner normalizes/validates min_vote_groups immediately after configuration merge and before MT5Feed, GUIDashboard and TradeLedger constructor calls. This is tested with the existing mocked AST constructor harness; it does not prove zero import-time/filesystem effects or native Windows behavior. A large valid integer quorum remains allowed and conservatively returns WAIT, not silently clamped to the number of categories.

## Tests and release gates
63 added regression methods cover positive-only quorum counting, invalid percentages/scalars/categories/sides, WATCH compatibility, lightweight/rich protocol, optional timeframe/direction/geometry, genuine integer quorums, NumPy integer normalization, scale invariance, underflow refusal, exact tie/no-evidence distinction, 0.65 conflict boundary, strongest/repeated/cross-timeframe category behavior, finite JSON output, unchanged valid votes, wording and early scanner resource rejection.

Against restored v2.5.60: 41 failures, 6 errors and 16 passes; these are outcomes, not 47 independent bugs. Patched focused suite: all 63 passed. Patched source suite: 2,023 passed, no skips. All 1,960 existing methods are retained with no assertions weakened or fixtures altered; only current build-version expectations change.

Release gates: source/clean-stage/extracted-archive full suites; 167 Python AST/compile checks; 2 standalone + 5 inline JavaScript syntax checks; static direct order_send scan; ZIP CRC, exact manifest membership and all 410 payload SHA-256 checks. Completed evidence is recorded in the final validation report. Existing legacy/shared-path warnings are not claimed resolved.

## Unchanged systems and remaining gates
No strategy variants, category weights, session definitions, financial sizing/portfolio limits, schema migrations, execution capability or historical decision repair were added. Web/paper/tracker schemas remain 4/3/3; OHLC manifest and Monte Carlo schemas remain 1. The shared live-MT5 backtest API remains disabled. Invalid quorum/candidate handling can change eligibility, so passing synthetic tests does not establish improved trading results.

Before enhancements:
1. Compare frozen old/new filtered candidates and voter decisions, especially formerly zero-weight groups, unknown categories and invalid configurations.
2. Complete native Windows/Tk/MT5 startup and intended-broker demo shadow runs, including spread spikes, rollover, DST, stale data and reconnects.
3. Agree the intended canonical session/calendar policy across research/live/portfolio controls.
4. Run sustained scanner/checker/process contention, forced shutdown/WAL recovery and cross-process writer tests.
5. Validate real-feed strict JSON, missing/stale economic-calendar policies and recent-versus-baseline drift monitoring.

Back up data, extract a fresh folder and do not run different builds against one state directory concurrently. No native GUI, Windows/MT5, broker feed or demo fills were tested here. All validation is Linux/source/synthetic/mocked.
