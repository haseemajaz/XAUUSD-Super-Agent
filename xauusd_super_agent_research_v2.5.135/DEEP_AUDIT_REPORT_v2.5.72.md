# Deeper corrective audit — v2.5.72

## Outcome and acceptance scope

This pass changes focus from EMA consumers to volume-derived evidence and the point where raw detector plans enter composite directional scoring. It reproduced false flat-market evidence, numerical failures and a registry/scanner guard mismatch, then added regression controls before patching. Release acceptance is **2,563 passing tests: 2,514 retained plus 49 new methods**, with full source, clean-stage and exact-final-ZIP runs and post-test payload-hash verification.

The application remains signal-scanning/paper-trading research software. No live-order capability, feature enhancement, dependency, calibration or strategy optimization was added. This is not a whole-software bug-free, security or profitability certification.

## Findings and corrections

### Flat volume evidence was directional when it should be neutral

With constant HLC values around 100 and positive constant volume, detect_volume emitted three contradictory rows: OBV Falling (BEARISH), VWAP Position labelled below VWAP (BEARISH) despite equality, and MFI Oversold (BULLISH) at MFI=0. A flat range can also make the raw directional plans geometrically unusable because ATR is zero; these are distinct numerical/geometry checks.

OBV now distinguishes positive, negative and zero signed flow. Zero produces no OBV direction. A price equality is neither a price rise nor decline, so it cannot produce a fabricated divergence. Exact close/VWAP equality now emits one NEUTRAL/WATCH VWAP context row, not a short bias. Zero positive/negative MFI flow is explicitly neutral 50 and supplies no extreme/oversold signal. MFI still uses the existing 20/80 boundaries and 14-row rolling convention; neutral handling corrects an undefined old denominator rather than adding a strategy.

### OBV cumulative arithmetic reversed or hid recent direction

An increasing 12-row history with int64 volume 10^18 per row overflowed its cumulative integer OBV, producing a bearish divergence despite actual recent positive flow. A separate large historical prefix (10^20) followed by unit-volume rising closes lost the recent increments when subtracting cumulative floats.

The detector only consumes the last five signed increments for its existing comparison, so it now sums that measured window with Decimal operands instead of constructing and subtracting a cumulative series. At least six observations are needed for a five-increment comparison; short histories no longer invent an OBV divergence from a default price direction. This is not a change to the sign-of-price-change OBV definition.

### VWAP admitted NaN text and a false direction

At ordinary prices and finite volume of 1e308, typical-price products and cumulative weights overflowed. A surviving raw pattern reported VWAP $nan (+nan%) with a bearish direction. Finite JSON checks do not catch invalid numbers embedded inside strings.

Typical prices are now computed with finite_mean and VWAP with the already-tested weighted_price_mean. The full-history weighting convention is retained; this is not a session-reset VWAP change. Percentage reporting uses Decimal operands rather than forcing an extreme finite ratio through binary64. Valid VWAP-equality context remains WATCH. Huge raw research plans can still be unrepresentable even if an indicator is valid; central geometry guards reject those plans rather than fabricate stops or targets.

A peer search found no separate OBV/MFI implementation to patch. The anchored VWAP in fib_fvg_analysis.py already uses finite_mean, weighted_price_mean and price_std; a 60-row probe with volume 1e308 per bar reports finite VWAP 100 as expected, so that peer is unchanged.

### MFI epsilon and product arithmetic distorted flow evidence

For monotonically rising prices, tiny positive volume such as 1e-30 produced MFI near zero under the old additive 1e-9 denominator and was incorrectly labelled oversold. Positive-only monetary flow should yield 100 regardless of a common positive volume scale. Finite huge products could also overflow and silently disable MFI behind a broad exception handler.

Added indicator_math.money_flow_index. It validates/copies four aligned finite Series, requires positive valid HLC geometry and nonnegative volume, and compares exact float-operand H+L+C sums before division. The common factor 1/3 cancels in the money-flow ratio. Decimal products and rolling positive/negative sums remain unconverted until the final [0,100] result. Both sums zero -> 50; only positive -> 100; only negative -> 0. Warm-up remains NaN through period-2, with the first result at period-1 and the first observation contributing no directional flow. Timestamps, cadence, finality and actual broker-volume semantics are not attested by this numerical helper.

### Volume-spike variance lost valid extreme activity

The existing tail-20 sample-standard-deviation formula could overflow its variance for large finite volumes (or underflow at tiny scales), losing a legitimate spike. The detector now computes the same sample variance and z-score with local Decimal arithmetic. The window, sample ddof=1, n>20 availability convention, >2 sigma trigger and confidence formula remain unchanged. The targeted large-volume spike now produces finite evidence. A further equality review also found that a volume spike with unchanged close was automatically labelled SELLING. That case now emits neutral WATCH activity, not an invented buy/sell direction; a dedicated regression covers it.

### Raw registry plans contaminated otherwise valid derived scores

patterns.scan_all already filtered geometry before creating a directional score, but detectors.run_detectors did not. A synthetic detector returning five high-confidence bullish rows with entry=100, stop=101 and target=99 produced a valid-looking derived LONG score, even though every input plan was impossible. Later removal of the bad rows did not undo their influence on that derived score. compute_confluence also counted such rejected rows as bullish evidence.

The registry now filters raw plans before composite scoring and filters derived output afterward. Direct detect_probability_score and compute_confluence also ignore invalid geometry. Raw geometry requires real scalar arithmetic fields, finite positive prices, bounded confidence, correct direction/ordering and representable directional R:R. Arrays, complex/bool/string raw detector fields are not silently coerced into valid raw plans. Neutral context remains WATCH, not trade admission. This is consumed geometry validation, not a complete plugin schema/security boundary or a new minimum-R:R threshold.

The first full test run exposed an important compatibility interaction: the public SignalFilter pipeline intentionally accepts numeric text and Decimal before normalization. Tightening raw geometry too early rejected a retained numeric-text adapter test. The fix preserves that existing public contract: normalize the four consumed arithmetic fields on an owned copy before applying the raw guard, then complete the existing scoring snapshot validation. Caller values/key levels are not mutated, and malformed candidates still fail before dedup claims. No retained test was changed to hide the issue.

## Reproduction and retained-test record

The initial 46-method suite produced 44 failure entries and 2 error entries, including multiple subtest failures. There were 36 unique nonpassing methods and ten passing controls, not 46 independent software bugs. The final 49-method suite adds a flat-close volume-spike neutrality control and two full-pipeline numeric-text/Decimal compatibility controls.

The initial complete run had 2,560 tests with one retained numeric-text pipeline error described above. An intermediate normalization implementation also exposed a redundant function-local copy import binding; that import was removed before the final reruns. The final suite passes after fixing production normalization order and binding, not weakening tests. Only test_demo_report.py, test_analysis_export.py and test_v23_hardening.py update build identity. Every other retained test file is byte-identical. No retained method, assertion, fixture, skip policy or tolerance is weakened. The evidence bundle retains the failed reproduction, first full run, final logs and complete source diff.

## Expanded frozen synthetic replay

Reused six SHA-256-frozen 240-row fixtures: ordinary trend, ordinary choppy, three-decimal prices, flat, tiny-scaled and huge flat. Added detect_volume and base/experimental registry runs to the previous 21 paths, for **144 cases per version**. Both versions complete all 144 normalized cases with finite numeric JSON output. This alone does not validate numeric text inside notes, hence the dedicated NaN-note regression.

- All original 21 paths are identical before/after on these fixtures.
- Ordinary trend/choppy, three-decimal and tiny-scaled new-path signal label sets/counts are unchanged on these specific fixtures.
- Flat and huge-flat volume outputs change from three falsely directional rows to one neutral VWAP context row.
- Each flat/huge-flat registry run changes from 23 raw/derived rows to 15; eight invalid-geometry rows were present before and zero remain after. This also removes derived evidence influenced by rejected plans; counts can reflect replacement of labels as well as removals.
- Every corrected base/experimental registry output in this replay passes the independent finite geometry/R:R check. Detailed removed/added label sets and counts are in replay_review.json.

These are synthetic controls, not actual broker candle/volume/fill replay, exhaustive strategy equivalence, calibrated win probabilities or proof of profitability. Direct legacy detector functions remain research-output generators; filtering a raw plan is not permission to trade a retained one.

## Integrity, upgrade and remaining gates

Baseline v2.5.71 ZIP SHA-256: b2bb59e7541cdffc9b24a7d9c5e38fe8aef06cbd08099f492ea26fda48c3a42d. Its CRC and all 456 payload hashes were verified before isolated extraction. The new release has 460 manifest-listed payloads and 461 archive members including its self-excluded manifest. Final ZIP SHA-256, CRC/membership and post-test payload verification are recorded with the exact extracted-suite log in the evidence bundle.

Python and JavaScript syntax are checked. A direct non-test order_send AST inventory remains a scoped static check, not proof against every dynamic execution mechanism. No tracker production/schema/history file is changed. Existing schema 3, microsecond identity constraints, audit binding and corrupt-state recovery caveats remain in force; there is no automatic historical repair, deletion, backfill or rekeying.

Back up runtime state/audit files, stop the application and extract into a fresh directory. Recompute research evidence rather than presenting old false/rounded values as equivalent to corrected outputs. Do not discard rejected state to bypass validation.

Keep enhancements paused pending actual broker-data replay and native Windows/MT5 shadow evidence, including symbol/volume/calendar conventions, reconnect/stale-feed behavior and platform locking. No real broker feed, fill evidence or native terminal was available in this Linux audit environment. These gates cannot be replaced by repeated unit-test-only release passes.
