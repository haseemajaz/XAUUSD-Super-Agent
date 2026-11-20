# v2.5.60 — Ranking hierarchy and honest confluence evidence

## Fixed
- Ranking now follows its documented grade → pattern-type priority → confidence hierarchy. Previously additive type points could be overwhelmed by confidence, promoting a lower-priority type within the same grade. Stable ties remain stable; the existing noisy-name penalty applies within a type.
- Direct ranking validates and normalizes copied candidates and known grades instead of sorting NaN or malformed evidence. A missing grade retains the C default.
- Confluence rejects negative/out-of-range/non-finite/boolean/unsupported confidence, invalid directional geometry, unknown directions, timeframe mismatches and unsupported groups. Numeric text is normalized consistently.
- HTF confluence context validates bias and finite 0–10 strength. Aggregation uses checked finite sums rather than unchecked arithmetic.
- No weighted evidence returns `score: null`, not a fabricated-looking 50. Balanced positive evidence still returns 50 and is labelled MIXED.
- Confluence identifies NONE, HTF_ONLY, SIGNALS_ONLY or SIGNALS_AND_HTF, supplies complementary BUY/SELL shares and explicitly labels the score DIRECTIONAL_EVIDENCE_SHARE.
- HTF-only output no longer implies signal confirmation; guidance no longer says Trade LONG/SHORT only and explains that the score is not a win probability or trade instruction.
- Returned HTF context and ranked key levels are detached from caller evidence. Corrected the remaining class usage example to unpack the five-value process result.

## Preserved policies and compatibility
Timeframe weights, HTF factor 50 and bias thresholds 68/56 are preserved. W1's old fallback weight 2 is now explicit; unknown timeframes no longer inherit it. Informational NEUTRAL/WATCH candidates remain excluded from directional confluence even with non-executable levels. No correlation discount or statistical calibration was added; repeated/correlated signals retain their descriptive weighting.

External readers must handle null score/shares for absent evidence and the additive score_kind/evidence_source/share fields. Rank ordering can change selected candidates where the old additive formula violated the documented priority; frozen replay and broker shadow comparison are required before relying on the change.

## Verification
52 new regression methods. Against the verified v2.5.59 baseline: 23 failures, 16 errors and 13 passes; not independent bug counts. Patched source: 1,960 passing tests, no skips, including all 1,908 existing methods. Full release checks are recorded in VALIDATION_REPORT_v2.5.60.txt. No strategy weights, session definitions, database schemas or order-execution capability were expanded.
