# Deep audit — v2.5.59

## Scope and outcome
Audited the scoring/adjustment entry points and master filter adjacent to v2.5.58's clock/dedup fixes. Reproduced defects before patching. This maintenance release does not certify all software paths, absence of bugs or profitability.

## Concrete reproductions on v2.5.58
1. Direct `recalibrate_confidence` with NaN confidence returned `(97.0, 'B', '')` because Python min/max clamping disguised the invalid number. The ordinary master filter's pre-existing geometry guard already skipped NaN; this was a direct-entry-point defect, not proof of live NaN admissions.
2. Direct `adjust_sl_tp` with entry 100, ATR -1, stop multiple 1.5 and target multiple 3 produced stop 101.5 and target 97 for a bullish candidate: reversed directional levels.
3. An M5 pattern supplied under the M1 scan key was returned under M1, retaining the M5 declaration. Group-level consumers and quotas could therefore operate on a different timeframe than scoring/dedup.
4. Confidence '90' passed the old float-coercing geometry guard and then crashed string-plus-float scoring. The new boundary normalizes supported numeric text into a copied candidate.
5. A valid first group consumed a dedup slot before a subsequent scoring error aborted the call. New batch staging completes validation/scoring/ranking before claims.
6. Shallow copies shared key-level lists; mutating the source after emission changed output evidence. New key-level copies are normalized and independent.

## Implementation
`signal_filter.py` adds finite real-scalar scoring normalization and detached candidate snapshots. The candidate contract includes supported timeframe, matching group where supplied, nonempty text name, text notes, enum pattern type/direction, finite 0–100 confidence, positive directional price geometry, aware microsecond-compatible UTC timestamp, positive finite key levels and finite R:R.

Direct recalibration validates the existing context enums and strength range 0–10 and demands a boolean killzone flag. Missing bias/strength/regime-name fields retain their old NEUTRAL/0 defaults; this is not a new missing-evidence production gate. The arithmetic directional score, weighting and grading remain unchanged, not converted into a calibrated probability.

Direct ATR adjustment requires positive finite ATR and multipliers for directional candidates and validates generated output. Neutral contexts retain their valid original levels; no adjustment is performed. This helper is not re-enabled inside the master filter: structural stops/targets remain preserved there.

The master filter snapshots all candidate groups before bias/scoring work and stages all selected groups before claims. Invalid geometry/confidence and neutral candidates retain the old skip behavior. Misrouting and malformed metadata fail explicitly. This is not a whole-batch transaction: a failure during the final claim phase can still leave earlier claims, and claims remain per-instance/per-key/in-process. No durable, cross-process or portfolio-reservation guarantee is added.

## Tests and release evidence
Added 46 focused methods covering NaN/Infinity/range/boolean/array/complex/temporal inputs, direction/geometry/R:R, HTF context, killzone flags, valid score and blocking preservation, numeric-text normalization, invalid ATR/multiples, overflow/nonpositive adjustment output, BUY/SELL precision, group routing, later-group failures, detached key levels, timestamp precision and offsets, invalid notes, WATCH/geometry skips and repeat dedup behavior.

Baseline v2.5.58 results: 33 failures, 4 errors, 9 passes. Failure/error totals are test outcomes, not independent defects. Source suite: 1,908 passed, no skips; all 1,862 existing methods retained. No existing assertions were removed/relaxed and no old fixtures changed in this release.

Release gates: source, clean-stage and extracted-archive full tests; 165 Python AST/compile checks; 2 standalone + 5 extracted inline JavaScript syntax checks; static direct order_send call scan; ZIP CRC, exact membership and 402 payload SHA-256 checks. The final validation report records completion. Reports and validation logs do not represent native broker tests.

## Preserved behavior and limitations
- No scoring-weight, session-window, strategy, sizing, portfolio-limit, schema, history-repair or execution expansion. Web/paper/tracker schemas remain 4/3/3; OHLC manifest and Monte Carlo schemas remain 1. Shared live-MT5 backtest API remains disabled.
- Supported numeric text is normalized intentionally. This is not universal arbitrary-object validation, immutable configuration or deep isolation of every custom pattern attribute. Key-level lists and standard numeric/timestamp fields are detached.
- Candidate timestamp validation is not freshness, exact source-candle ownership, closed-candle attestation or evidence alignment to evaluation time. Upstream validators and downstream admission policies remain necessary.
- Direct rank/confluence utilities, HTF/regime OHLC validation and global numeric converters were not redesigned. Existing suite warnings (pandas deprecated frequency, legacy nanosecond conversion and a shared converter's complex coercion) remain outside this scoped fix; zero warnings is not claimed.
- Missing HTF history retains the existing neutral fallback. Fail-closed evidence readiness is handled by other qualification paths; this audit does not silently change that policy.
- Documentation now accurately describes the filter method, return tuple, session penalty and actual arithmetic scoring. No mandatory killzone-only rule was added.

## Pre-enhancement gates
1. Establish an intended canonical session/calendar policy across fixed-UTC research, DST-aware live timing and portfolio groups.
2. Native Windows/Tk/MT5 startup and sustained scanner/checker tests on the intended broker.
3. Frozen-signal OHLC/tick/demo comparisons covering costs, structural levels, spread spikes, rollover, DST, stale data and reconnects.
4. Process-level contention, forced shutdown/recovery and cross-process state-writer tests.
5. Real-feed strict-JSON and missing/stale economic-calendar policy validation.

Back up data and extract a fresh folder. Do not run different builds concurrently against one state directory. All tests in this audit are Linux synthetic/mocked/source tests; no native GUI, real broker feed or demo fills were exercised.
