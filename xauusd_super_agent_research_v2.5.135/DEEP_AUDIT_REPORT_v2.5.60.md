# Deep audit — v2.5.60

## Baseline recovery
The computer became available again but the v2.5.59 working directory was absent. Restored the delivered ZIP after verifying archive SHA-256 `929440c2f1de85ee15ebc46fd97165e8185fb34a8db16b25d910658a7b6614c9`, ZIP CRC and all 402 manifest-listed payload hashes. The audit uses that exact delivered baseline, not an older working tree.

## Scope
Direct ranking and multi-timeframe confluence paths in signal_filter.py, their live scanner use and output semantics. The independent strategy voter and server's separate backtest confluence API were inspected for routing but not redesigned. This is a bounded maintenance audit, not proof that all bugs are absent or that the software is profitable.

## Reproductions
1. Same-grade CANDLE confidence 100 outranked PROBABILITY confidence 20 despite the documented type-before-confidence hierarchy. Additive points permitted one dimension to overtake an earlier priority. Tuple ordering now makes the intended hierarchy explicit.
2. A bullish signal with confidence -100 and HTF BULL strength 1 produced global BULLISH score 100 while its M5 vote said SELL. Direct confluence did not validate confidence and treated negative weight as usable evidence. New input contracts reject the invalid candidate.
3. An empty/neutral confluence summary returned score 50 although there was no weighted evidence. A missing-evidence null now differs from balanced positive evidence at 50.
4. HTF-only evidence could return Strong BUY bias, zero qualified signals and Trade LONG only. This is a normalized directional share, not a calibrated probability or execution instruction. HTF-only provenance and risk-review guidance now make that boundary explicit.
5. Direct ranking admitted unknown grades and malformed values; confluence admitted unsupported timeframes and invalid HTF strength. Shared copied scoring candidates, explicit grade/timeframe contracts and checked sums prevent those inputs being reported as evidence.
6. Returned confluence HTF context aliased the caller mapping. A later caller mutation could alter the reported reasons. The mapping is now detached.

## Implementation and behavior
Rank keys are (grade priority, pattern-type priority, confidence plus the existing noisy-name penalty). Higher grade dominates type; type dominates confidence. Equal keys retain input order. Ranking returns normalized snapshots; standard fields/key levels are detached, while arbitrary custom pattern attributes are not universally deep-isolated. All candidates are validated before sorting, including supported timestamp precision and finite directional geometry.

Confluence accepts supported timeframe groups and validates every directional candidate via the v2.5.59 scoring snapshot contract. NEUTRAL/WATCH candidates are ignored as directional evidence, preserving informational contexts whose levels need not be executable. Group routing and direction must still be valid. HTF missing bias/strength retains the existing NEUTRAL/0 defaults; this is not a new fail-closed missing-HTF policy.

Weights remain M1=1, M5=2, M15/M30=3, H1=5, H4=7, D1=10; W1 keeps its old fallback value 2 explicitly. Unknown timeframe names now fail rather than receive weight 2. Directional HTF contributes strength*50; strength must be finite in 0–10. Positive evidence shares use checked finite sums and complementary percentages. Bias thresholds >68 and >56 and the integer maximum-share score remain unchanged for valid evidence.

Output adds score_kind DIRECTIONAL_EVIDENCE_SHARE, evidence_source NONE/HTF_ONLY/SIGNALS_ONLY/SIGNALS_AND_HTF and buy_share_pct/sell_share_pct. Without positive total weight, score and both shares are null; bias remains NEUTRAL. Balanced positive weights still return MIXED and score 50. HTF-only weight can still produce a 100 directional share but is explicitly not signal confirmation or a probability. Signal counts remain directional candidate counts, not independent evidence counts or guaranteed trade eligibility. Guidance is risk-review language, not an order instruction.

## Regression evidence
52 new methods cover documented priority, grade/penalty/tie behavior, unknown grades/types, invalid scalar values, numeric text and detached snapshots, negative confidence contradictions, geometry/routing/containers, invalid HTF input, no/zero-weight evidence, HTF-only source, balanced evidence, preserved valid weights, complementary shares, detached context, neutral WATCH behavior, legacy W1 weight and five-value filter integration.

Against restored v2.5.59: 23 failures, 16 errors and 13 passes. These are regression outcomes, not 39 independent defects. Patched source suite: 1,960 passed with no skips. All 1,908 existing test methods are retained; existing test edits are build-version expectations only, with no assertions weakened or fixtures altered.

Release gates comprise a clean-stage and extracted-archive full suite, 166 Python AST/compile checks, 2 standalone + 5 inline JavaScript syntax checks, static direct order_send scan and ZIP CRC/exact membership/all 406 payload SHA-256 checks. Completed results are in the final validation report; Linux/source/synthetic/mocked validation is not native broker certification.

## Compatibility and boundaries
- External consumers must accept null score/shares and additive confluence metadata. Scanner status reads bias and counts, not score arithmetic, and remains covered by the full suite. Context can persist null through JSON; no database migration is needed.
- The ranking correction can change which setup is selected; it does not empirically prove better performance. Freeze old/new signals and compare before broker deployment.
- No new strategy variants, scoring weights, session windows, sizing limits, order execution or historical repair. Web/paper/tracker schemas remain 4/3/3; OHLC manifest and Monte Carlo schemas remain 1. Shared live-MT5 backtest API remains disabled.
- Repeated/correlated signals are still summed descriptively. No deduplication, correlation model, independence claim or out-of-sample probability calibration was added. The independent evidence-group voter remains separate.
- Validation of candidate timestamps is not freshness or source-candle ownership. HTF/regime OHLC finality, intended calendar policy and admission qualification remain separate responsibilities.
- Detached HTF context is not universal validation of every arbitrary extra context value; upstream strict-JSON validation remains necessary. Ranking snapshot detachment is not immutable configuration or universal custom-attribute isolation.
- Existing suite warnings from legacy/shared paths are not claimed resolved. Static zero direct order_send sites does not prove absence of every possible dynamic execution path.

## Remaining enhancement gates
1. Agree the intended canonical calendar/session policy across fixed-UTC research, DST-aware live filters and portfolio grouping.
2. Native Windows/Tk/MT5 startup, scanner/checker concurrency and intended-broker demo shadow runs.
3. Frozen old/new candidate comparisons, bid/ask tick replay and demo fills, including costs, structural levels, spread spikes, DST, rollover and reconnects.
4. Sustained process contention, forced shutdown/WAL recovery and cross-process state writers.
5. Real-feed strict JSON, missing/stale economic-calendar policy and recent-versus-baseline drift monitoring.

Back up existing data, extract a fresh folder and do not run old/new builds concurrently against the same state directory. No native GUI, Windows MT5, live broker feed or demo fills were exercised in this audit.
