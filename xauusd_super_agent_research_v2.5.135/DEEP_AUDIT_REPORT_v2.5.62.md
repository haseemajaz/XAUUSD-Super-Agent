# Deep audit — v2.5.62

## Baseline and scope
Verified delivered v2.5.61 archive SHA-256 `5a2e0b912b8ee0b884f9e119dcb124d3528a534cc7cbcceca34132ee3732b77e`, CRC, exact membership and all 410 payload hashes. The working source payloads were also compared against those hashes before making an isolated v2.5.62 copy.

Audited regime_router.py, scanner/MTF routing integration and the policy callback/output boundary. This is a bounded maintenance audit, not certification that all software paths are bug-free or profitable. The main filter already protects many candidate fields; direct router reproductions do not establish that malformed metadata reached an actual broker-connected scan.

## Reproduced defects
1. SMC with regime name TYPO, None or missing name returned allowed=True. Unknown state escaped all regime-specific branches; missing state silently defaulted to NEUTRAL. New input validation requires one explicitly known name.
2. Unknown pattern category FAKE was allowed in NEUTRAL. Invalid grades or incomplete text metadata were likewise not consistently rejected before decisions. New metadata contracts fail explicitly.
3. M5-declared candidates were returned under H1 groups. New supported-timeframe and optional-declaration checks prevent that mismatch.
4. SMC EMA-tab-stack and trendline-multiple-space/newline-break names bypassed configured RANGING phrase gates. Normalized case/ordinary whitespace now makes these equivalent to the existing phrases.
5. Each candidate re-read mutable regime context, allowing one batch to mix NEUTRAL and VOLATILE decisions. The new batch reads the original regime name once and gives evaluations owned stable context copies.
6. Routed output aliased caller objects. Changing caller names, category values, key levels or nested context after return changed emitted evidence. Standard candidates are now copied before evaluation/output.
7. A custom evaluate override returning permission string 'False' was treated as true by the batch loop. The returned permission/reason contract is now checked before routing output can be published. Valid custom evaluate overrides remain dispatched.

## Contracts and algorithm
Supported names are NEUTRAL, TRENDING_UP, TRENDING_DOWN, RANGING and VOLATILE. Names are explicit and case-sensitive; invalid casing is not silently normalized into a policy. Missing/unknown regimes fail even with no candidates. Context naming validation is not proof of valid market data: upstream known-NEUTRAL fallbacks remain unchanged.

Pattern routing metadata comprises a nonempty text name, known model category and known grade. Missing grade defaults to C; supplied invalid grades fail. Supplied timeframe must be supported and, in a batch, match its group. The lightweight metadata protocol is retained, so absence of a timeframe is not invented or certified. Numeric confidence, directional geometry, candle age, timestamps, symbol/account identity and execution eligibility are outside this family router and still need their existing qualification/admission validators.

Base family rules remain unchanged: TRENDING_UP/DOWN allow SMC/CHART/INDICATOR/HTF_BIAS/PROBABILITY; RANGING allows SR/CANDLE/SMC/FIBONACCI/PROBABILITY subject to the same breakout phrases; VOLATILE requires grade A and SMC/HTF_BIAS/PROBABILITY. Explicit NEUTRAL retains its permissive family behavior, even for valid grades that another qualification layer would reject. RouteDecision.allowed means family permission, not trade approval.

Breakout phrases remain breakout, trendline break, continuation and ema stack. Matching uses case-folded, collapsed ordinary whitespace. This is lexical matching, not semantic strategy classification or a new synonym/hyphen/transliteration model. It intentionally changes only previously bypassed formatting variants.

Batch routing captures one original regime name, copies the context and prepares copied candidates/metadata before evaluating policies. Each public evaluate call gets a context copy, preserving custom overrides and preventing earlier context mutations leaking into later calls. Permissions must be native bool and reasons nonempty text. Legitimate denied decisions remain ordinary RouteDecision results; malformed inputs/decision contracts raise ValueError and no partial-prefix batch is returned. There is no persistent routing state or durable transaction.

## Ownership and extension limits
Standard Pattern/SimpleNamespace outputs and nested evidence are detached through deepcopy. Output object identity therefore differs from input; consumers must not rely on identity-based routing. Metadata fields are not silently rewritten and numeric levels/confidence are not rounded or recomputed.

Copy failures abort rather than silently fall back to aliases. This is not immutable output, atomic isolation against concurrent caller mutation during copying, or a guarantee for arbitrary custom __deepcopy__/property implementations. Class policy sets/custom hooks remain trusted and can define custom behavior for valid contracts. A custom evaluator can mutate its copied candidate; this audit checks permission/reason types but does not independently authenticate every custom policy or side effect. Callers and downstream qualification must preserve the relevant metadata/provenance contract. No native concurrency/performance certification is claimed.

## Regression evidence
53 new methods cover malformed/unknown/missing regime contexts, empty batches, categories/grades/names, lightweight compatibility, optional timeframe metadata, invalid grouping/containers, captured-once context, copied names/category/nested evidence, preserved group order/reasons/empty groups, whitespace phrase bypasses, all configured phrases, trend/range contrast, grade behavior and unchanged numeric values. The policy matrix covers 13 known categories across 5 regimes (65 subcases). Valid public custom override dispatch and malformed decision permissions/reasons are also tested.

Baseline v2.5.61: 30 failures, 8 errors and 15 passes; these are outcomes, not 38 independent defects. Patched source suite: all 2,076 passed with no skips. All 2,023 existing methods remain; no existing assertions were weakened or fixtures altered. Only current build-version expectations change.

Release gates: clean-stage and extracted-archive full suites; 168 Python AST/compile checks; 2 standalone + 5 inline JavaScript syntax checks; static direct order_send scan; ZIP CRC, exact membership and 414 payload SHA-256 checks. Completed results appear in the final validation report. Existing legacy/shared-path warnings are not claimed resolved.

## Unchanged systems and next gates
No family sets, scoring weights, session definitions, sizing/portfolio limits, strategy variants, execution capability, database migrations or historical repairs were added. Web/paper/tracker schemas remain 4/3/3; OHLC manifest and Monte Carlo schemas remain 1. Shared live-MT5 backtest API remains disabled. Formatting/invalid-context corrections can change selected candidates; unit success does not demonstrate improved trading performance.

Before enhancements:
1. Freeze and compare old/new routing decisions, including missing/unknown context, whitespace variants, custom policies and downstream voter behavior.
2. Complete native Windows/Tk/MT5 startup and intended-broker shadow/demo tests covering spread spikes, stale data, reconnects, rollover and DST.
3. Agree the canonical session/calendar policy across research/live/portfolio definitions.
4. Run scanner/checker/process contention, forced shutdown/WAL recovery and cross-process writer tests.
5. Validate real-feed strict JSON, stale/missing calendar policy, upstream regime data quality and recent-versus-baseline drift monitoring.

Back up data, extract a fresh folder and do not run different builds against one state directory concurrently. All validation here is Linux/source/synthetic/mocked; no native Windows GUI, MT5 broker feed or demo fills were tested.
