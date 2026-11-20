# v2.5.59 — Scoring boundaries and staged signal batches

## Corrected
- Direct confidence recalibration now rejects NaN/Infinity, out-of-range and boolean confidence, unsupported scalar types, malformed geometry and non-finite R:R before arithmetic. Previously a direct NaN-confidence call returned a 97 score; the existing master filter already skipped ordinary NaN candidates.
- Scoring context rejects unknown HTF biases/regimes, non-finite or out-of-range HTF strength and nonboolean killzone flags. Valid weights, grades, clamps and blocking thresholds are unchanged.
- Candidate arithmetic uses detached, normalized finite floats; supported numeric text no longer passes geometry checking only to crash later string arithmetic. Names, notes, pattern types, timestamps and key levels have explicit contracts.
- Scan groups must use supported timeframes and agree with each candidate's declared timeframe. An M5 candidate can no longer be emitted under M1.
- Emitted key-level lists are detached from the source candidate and contain positive finite floats.
- Every group is validated/scored/ranked before any dedup claims. A later routing or scoring failure no longer consumes an earlier group's slots without returning the batch.
- Direct ATR level adjustment rejects nonpositive/non-finite ATR or multipliers and verifies finite, positive directional output, including arithmetic overflow and precision collapse. The master filter still preserves detector structural levels rather than applying this optional helper.
- Corrected filter documentation: `process`, not nonexistent `filter`; five-value return; killzone score bonus/penalty, not a mandatory killzone-only gate; actual scoring weights and no calibrated-probability claim.

## Compatibility
Numeric text remains explicitly normalized; caller patterns are not mutated. The master filter retains its skip behavior for invalid geometry/confidence and neutral WATCH candidates. Malformed routing/metadata now fails the batch before claims. Supplied candidate timestamps must be aware and at supported microsecond precision; this is not a source-candle match/freshness guarantee. Session policies, sizing/admission rules and persisted schemas are unchanged.

## Verification
46 new regression methods; against v2.5.58 they returned 33 failures, 4 errors and 9 passes. These outcomes are not independent bug counts. All 1,862 existing methods are retained, for 1,908 passing source tests. Clean-stage, archive and checksum checks are recorded in the validation report. No native Windows/MT5 or broker execution testing was performed.
