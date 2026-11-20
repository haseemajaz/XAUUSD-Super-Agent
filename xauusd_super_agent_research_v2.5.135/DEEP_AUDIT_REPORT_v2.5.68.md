# Corrective build and deeper audit — v2.5.68

## Outcome

The previously reproduced defects are corrected, and a deeper pass corrected related issues in neighbouring research modules. This is a stabilization release, not a strategy enhancement. The supplied v2.5.67 archive remains unchanged.

**Validation: 2,369 tests pass — 2,284 retained plus 85 new regression/control methods.** All 25 original audit assertions now pass. Failing-check counts are not counts of independent production bugs.

## Corrections

| Area | Fix and scope |
|---|---|
| SMC precision | Raw finite swing, block, close/trigger and consumed distance values determine structure/zone decisions, rather than two-decimal rounding. |
| BOS/CHOCH ordering | Deduplicate and order candidates by actual break time before updating bias. All levels broken by one close use the same preceding bias. |
| Shelf/pool timing | SMC uses the latest cluster-member confirmation. Fib pools begin after their two-bar right-side confirmation. First/last metadata follows time, not price sorting. |
| Equal structure | Equal highs/lows are EH/EL; flat structure is TRANSITION instead of a false BEARISH label. |
| Fibonacci decisions | Raw levels drive equilibrium, OTE, golden pocket, reactions and overlaps. Exact range equilibrium is EQUILIBRIUM. |
| Measured geometry | Remove denominator floors from scoped matrix/SMC positions, FVG widths/quarters/mitigation, ATR ratios and peer FVG research scoring. Flat profiles keep the actual single price. |
| Public input contracts | Shared capture validates supported frames, unique columns, real finite OHLC(V), geometry, nonnegative volume, and aware unique increasing timestamps. Return owned numeric UTC data to matrix/SMC/Fib/FVG research. |
| UTC stability | SMC session grouping normalizes to UTC; existing fixed UTC windows are unchanged. This is not a DST/calendar redesign. |
| Finite arithmetic | Stable midpoint, weighted-price mean and deviation helpers; owned Heikin-Ashi inputs; stable legacy ATR fallback. Corrects reproduced overflows, not every extreme arithmetic path in the engine. |
| Advisory geometry | An old inverted gap could yield a SELL advisory stop below its trigger. Invalid stop/trigger/target geometry now yields no conditional plan. Raw plan prices are retained. |
| ADX duplication | Use the existing shared SMA DM/TR/DX implementation. Mature flat ADX is 0 instead of a missing-value fallback 20; short warm-up stays 20. Threshold 22 and smoothing convention are unchanged. |

## Explicit policies and compatibility

- A flat reference range has no distance unit: range position is explicitly 50%, even if price is outside a flat historical reference. Positive measured reference spans remain unclipped; genuine breakouts can exceed 100% or fall below 0%.
- Flat volume profile POC and both bounds equal the measured price. The retained coverage_pct=70 field is the existing target, not exact realized coverage.
- Scoped SMC/Fib/FVG-research flat ATR retains the existing 0.1%-of-close fallback. Positive ATR ratios no longer add a 1e-9 floor. Unrepresentable fallback/derived arithmetic is rejected.
- Same-close levels are classified against pre-close bias. Opposing directions in one close reset subsequent bias to neutral. This deterministic convention does not prove intrabar order.
- EH/EL are new sequence labels. Numerical evidence and persisted zone identities can differ. No scoring threshold, timeframe weight, risk gate or Four-Price Doji tolerance was retuned.
- Copying does not promise atomic capture against concurrent external mutation. Freshness, nominal closure and actual broker-finalized bars remain separate upstream responsibilities.

## Test preservation and fixture transparency

Three retained files only update expected identity from 2.5.67 to 2.5.68: `test_demo_report.py`, `test_analysis_export.py`, `test_v23_hardening.py`.

`test_fib_fvg_analysis.py` previously forced a 97,000 high while leaving that candle's open/close above 98,000. Full-frame validation correctly rejects this. Its close/low are repaired to 96,950/96,900, preserving the intended 97,000 high and gap. Every existing test method/assertion is retained: none is skipped, deleted or weakened. The evidence diff shows this change.

The 85 new methods include the original 25 audit checks and mirrored bearish cases, same-close ordering, confirmation windows, equal structure, raw geometry, scalar/array/complex/datetime rejection, numeric text/Decimal support, UTC equivalence, no-mutation checks, finite weighted arithmetic, tiny/large values and conditional-plan geometry.

## Frozen synthetic replay

Six frozen 240-row fixtures were replayed before/after: ordinary trend, ordinary choppy, three-decimal prices, flat, tiny-scaled and huge flat. Exact inputs and SHA-256 hashes accompany the evidence. These are generated controls, **not historical broker candles**.

Reviewed observations:
- Matrix results match on the three ordinary/three-decimal nonflat fixtures. Flat/tiny boundary outputs change as expected.
- Nonflat ordinary SMC trend labels remain unchanged in these controls. Flat changes from false BEARISH to TRANSITION. Tiny-scaled precision can materially change structure.
- FVG research results match on ordinary, three-decimal and flat fixtures; tiny-scaled results change after measured scoring corrections. This is not exhaustive strategy equivalence.
- Ordinary mature ADX differs by at most approximately 3.6e-15 in these controls; flat mature ADX changes 20 to 0 as documented.
- Ordinary Heikin-Ashi maximum absolute differences are approximately 4.6e-13; no open/close direction changes occurred in the controls.
- SMC/Fib packet prices, event types, shelves and zone bounds can change. Actual broker-data replay remains required.
- Previously non-finite huge flat HA/SMC controls now return finite data. Other out-of-range derived arithmetic may still be rejected.

## Verification

Baseline archive SHA-256: `a235c60fa1b507a5b8a7b60d1a8de4543dedef08d2e565d0da3ef567c9f3076d`; checksum, CRC and all 436 supplied baseline payload hashes were verified in the preceding audit.

- 180 Python files parse; 2 standalone JavaScript files plus 5 inline scripts pass syntax checks.
- Non-test direct order_send AST call sites: 0. This does not exclude every dynamic execution path.
- Clean-stage and re-extracted final ZIP complete suites pass **2,369 tests**, no skips reported.
- Final ZIP CRC, exact membership and all payload hashes are verified. The release manifest excludes itself; ZIP SHA-256 is supplied separately.
- Linux: Python 3.13.14, pandas 3.0.6, NumPy 2.5.3, SciPy 1.18.1, Flask 3.1.3, Flask-CORS 6.0.5, Werkzeug 3.1.9. Runtime logs/databases/caches and audit dependency binaries are excluded.

## Remaining gates before enhancements

1. Back up persistent state, extract fresh, and do not overwrite a running scanner or share writable state between concurrent processes.
2. **Real frozen broker-data replay has not been performed.** Review structure/event/zone deltas and tracker identities; do not silently rewrite history or combine differently versioned statistics.
3. **Native intended-broker Windows/MetaTrader5 shadow tests have not been performed.** Verify reconnects, account/symbol changes, rollover/DST, stale/forming bars, spreads and broker precision/specifications.
4. Other modules retain historical epsilon, rounding and fallback conventions. This pass does not certify every indicator, session calendar, storage/concurrency or security path; no blanket epsilon deletion was applied.
5. No new execution capability, database migration, automatic history repair, strategy optimization or profitability assessment was added.

**Recommendation:** this corrective build is ready for real-data replay and broker shadow validation. Keep feature enhancements paused until those gates are satisfied. Passing tests are evidence of the tested contracts, not proof the entire software is bug-free or safe for real-money trading.
