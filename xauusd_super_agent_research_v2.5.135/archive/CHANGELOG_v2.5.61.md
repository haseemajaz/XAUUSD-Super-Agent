# v2.5.61 — Positive voter quorums and early configuration validation

## Corrected
- Only positive representable evidence enters group maps or satisfies quorum. Previously a zero-confidence group, or NaN clamped to zero by max, could count as the second confirming group.
- Direct voter inputs now reject invalid percentages, unsupported scalar types, unknown signal sides/categories, invalid containers and unsupported/mismatched timeframe declarations.
- Supplied direction metadata must agree with the signal. Supplied directional price geometry must be complete, finite, positive, correctly sided and have finite R:R. Lightweight signal/ptype.value/confidence objects remain supported; missing optional geometry/provenance is not attested.
- min_groups must be a genuine positive integer. NumPy integers normalize to native ints; bool, float, text, NaN, zero and negative settings fail explicitly. Large valid quorums remain conservative WAIT requirements rather than being clamped.
- Scanner validates min_vote_groups before feed, GUI and ledger constructor calls, avoiding repeated cycle failures or a disabled quorum from invalid settings.
- Checked totals replace unchecked sums. Removing the arbitrary denominator floor restores scale-invariant margins for small representable positive evidence; underflowing positive strengths fail explicitly.
- Balanced positive opposing evidence returns WAIT with conflict true and no preferred-side group count; empty evidence remains WAIT without conflict.
- Reason text describes positive distinct category groups, not demonstrated statistical independence, and labels the score a directional margin rather than a win probability.

## Preserved
Category mappings, seven group weights, strongest-per-category/per-side aggregation, default quorum 2 and conflict ratio 0.65 are unchanged. Repeated/cross-timeframe candidates in one category cannot increase the group count. WATCH contexts remain ignored as directional evidence. No session, strategy, sizing, execution, database schema or historical decision repair was added.

## Verification
63 new regression methods. Restored v2.5.60 baseline: 41 failures, 6 errors, 16 passes; these are test outcomes, not independent bug counts. Patched source: 2,023 passed, no skips, including all 1,960 existing methods. Existing assertions/fixtures are preserved; old test changes are build-version expectations only. Full release validation is recorded separately.
