# Deeper corrective audit — v2.5.70

## Outcome and scope

A further source-level and fault-injection audit reproduced additional defects in peer moving-average calculations and persisted tracker recovery. Corrected those paths without adding features, order execution, strategy optimization or dependency changes. This is a bounded corrective release, not certification that the entire application is bug-free or profitable.

The release target is **2,471 passing tests: 2,428 retained and 43 new regression/control methods**. Release acceptance requires complete-suite passes in source, a clean staging tree, and a fresh extraction of the exact final ZIP, plus archive/hash verification. Detailed outcomes are recorded in VALIDATION_REPORT_v2.5.70.txt and the separate evidence bundle.

## Reproduced findings and fixes

### 1. The earlier stable EMA correction had not reached two validated peer engines

In a 240-row history with closes at the float immediately above 100 followed by 100, MA/RSI EMA13/EMA200 could exceed every observed close. Rounded weighted-sum arithmetic also changed the ribbon position and created crossing artifacts. In a 60-row candle-matrix control using 8027.875534209195 and its next representable float, EMA50 exceeded the observed maximum and produced DOWN instead of the stable recurrence's FLAT result.

MA/RSI's seven price EMA spans and candle-matrix EMA20/50 now reuse indicator_math.ema_series. First-observation seeding, adjust=False semantics, spans and all downstream thresholds remain unchanged. The intended arithmetic is the rounded delta recurrence, not exact real-number EMA; one-ULP moves may leave a long EMA at its prior endpoint. Ordinary outputs need not be bit-identical to pandas.

This correction is deliberately scoped. Other legacy engines still have their own price EMA and signed MACD/signal EWM paths. Those are not certified by this release; blindly applying a positive-price helper to signed oscillator data would be incorrect.

### 2. Separately scaled VWMA prices and volumes lost valid contributions

For ten prices of 1e308 with volume 1e-308 followed by ten prices of 1e-308 with volume 1e308, independent price/volume scaling underflowed the products and raised an error. The true weighted mean of the exact binary64 operands is representable, approximately 2e-308.

Mature MA/RSI VWMA windows now use the shared exact-operand weighted-price mean. Partial windows still use the historical unweighted SMA warm-up, and genuine all-zero volumes still use the finite arithmetic mean. A simple symmetric ordinary-price control also removes a one-ULP weighted-mean error. This is arithmetic correction, not a change to which volume field the engine consumes or an attestation of broker volume semantics.

### 3. WMA normalization drift contaminated flat HMA evidence

Normalizing the integer weights to binary64 before dot products could move a constant WMA away from its input. A constant close of 1e16+2 yielded an HMA55 below that price even though the history was flat.

Added a reusable finite signed weighted_mean using Decimal representations of exact float operands and nonnegative weights, with 3000 plus row-count digits of local precision. WMA uses its original integer weights directly and divides only after summation. Signed support is necessary because HMA intermediates can legitimately be negative. A zero result is valid for the generic helper; positive-price callers retain their stricter positive contract. No epsilon denominator or display rounding was introduced.

### 4. HMA overflowed an intermediate despite a representable final value

A 240-row constant history of 1e308 was rejected by MA/RSI because 2*WMA overflowed before the second WMA was subtracted, although the complete extrapolation equals 1e308. HMA now evaluates the complete extrapolation with Decimal operands and converts afterward. A genuinely nonrepresentable intermediate extrapolation is explicitly rejected rather than leaking infinity/NaN into a rolling calculation. Periods, warm-up shape, root-period convention and formulas remain unchanged.

### 5. JSON exponent overflow bypassed the tracker constant filter

json.loads treats 1e400 as an ordinary numeric token and converts it to infinity; parse_constant only catches spellings such as NaN and Infinity. A modified stored quality metric or unknown metadata could therefore survive the read boundary. Recovery could rebuild the event mirror before a later finite-JSON check rejected the data; in some paths invalid stored values could remain exposed.

Tracker parsing now checks every JSON floating-number token for a finite binary64 result, including nested and unknown metadata, before any publication. Negative overflow is covered too. Stored generation timestamps are validated at the common read boundary, so explicit recovery cannot skip their validity check. Finite unknown metadata remains compatible.

### 6. MIRROR snapshots had weaker validation and promotion could hide corruption

MIRROR last_batch events previously received only collection/count/delivery-ID checks. Changed zone geometry or an invalid occurrence timestamp could be published as the latest event projection. MIRROR-to-AUDIT promotion also replaced the old events/count before validating them, masking a malformed snapshot.

All snapshot events now validate occurrence/formation ordering, canonical zone identity and geometry, known lifecycle state and event/transition target consistency. Pending/receipt event validation shares that check. Original MIRROR snapshots are fully checked before promotion. AUDIT snapshots still must match their checked publication packets and hash-chain receipts; a valid promotion still does not manufacture audit evidence for old mirror-only history.

## Failure evidence and retained tests

The initial 35-method reproduction suite had 20 failures and 2 errors, with 13 passing controls. These are multiple assertions/cases across related defect families, not 22 distinct production bugs. The final suite adds eight direct shared-helper contract methods for 43 new methods total.

The first complete-suite run found one additional compatibility assertion: a retained precision test expected bit-for-bit pandas EMA weighted-sum arithmetic. That assertion was not weakened or skipped. Two arithmetic-specific expected values in test_v2564_ma_rsi_integrity.py now use an independent first-seeded delta recurrence, still with exact equality. Three other retained test files update only the expected build version. All retained test methods and assertions remain; every other retained test file is byte-identical. The evidence bundle includes the initial failed run, source diff and final test logs.

Fault-injection rejection tests compare tracker state, mirror and audit file bytes. Corrupt stored evidence must be rejected before rebuilding the mirror, draining committed audit work or changing those bytes. Lock files/directories may still be touched. Valid mirror reconstruction, audit promotion, exactly-once pending delivery and intentionally unverified historical rows remain covered by positive controls and retained process/crash tests. This does not create an atomic multi-file/audit transaction or authenticate attacker-rewritten state.

## Synthetic replay review

Reused six SHA-256-frozen, 240-row synthetic fixtures: ordinary trend, ordinary choppy, three-decimal prices, flat, tiny-scaled and huge flat. Added MA/RSI to the previous eight paths: candle matrix, SMC, Fibonacci/FVG analysis, FVG research, playbook ADX, Heikin-Ashi, filter regime and HTF bias.

- Baseline: 53 of 54 cases succeeded; huge-flat MA/RSI failed at HMA.
- Corrected: all 54 cases succeeded and serialized finite JSON.
- SMC, Fibonacci/FVG, FVG research, ADX, Heikin-Ashi, filter regime and HTF bias were identical.
- Where both versions succeeded, compared MA/RSI bias, score, conflict, reasons, ribbon state/position/crosses/compression/squeeze and candle-matrix bias/trend/pattern labels were unchanged on these fixtures.
- MA/RSI raw moving-average values changed by up to about 1.51e-11 on ordinary fixtures and 1.34e-26 on the tiny fixture. Candle-matrix raw score differences were below 1.6e-12. Targeted boundary controls intentionally change as described above.

Synthetic stability is not real broker candle/fill validation, exhaustive strategy equivalence, calibrated probability or profitability evidence.

## Additional review and limits

Reviewed adjacent audit-log verification, completed live-publication finite serialization, backtest result parsing, and remaining direct EMA consumer locations. No additional changes are claimed for those readers/engines; the reviewed audit chain already canonicalizes with allow_nan=False before acceptance. Retained tests cover broader application areas, but are not a security audit or native platform certification. A static search for direct non-test order_send calls is only a scoped source check, not proof against every possible dynamic execution path.

## Upgrade and remaining gates

- Baseline ZIP SHA-256: 2a44f606c74071092405607a612c465f6cad0e2d363c5c568dd789c1a6d63a58. CRC, exact archive membership and all 448 payload hashes verified before patching.
- Tracker schema remains 3. Valid microsecond zone identities, existing receipts and audit payloads are not rekeyed or migrated. Historical data is not automatically repaired.
- Back up state and audit files, stop the application and extract the release into a fresh directory. A newly rejected corrupt state needs backup-based verified review; do not delete it, hand-edit hashes or reset history merely to bypass validation.
- The previous microsecond-only timestamp contract remains in force. Nonzero submicrosecond tracker timestamps are still rejected.
- Recompute research outputs and compare with a frozen sample of your actual broker data before adopting the changed arithmetic. Do not represent old/new numerical evidence as interchangeable.
- Native Windows/MT5 connectivity, filesystem locking on that platform, actual broker symbol/volume/calendar conventions, reconnect/stale-feed behavior and shadow operation still require the intended environment. No real broker data or terminal was available here.
- Keep further enhancements paused until those environment/data gates pass. This Linux test release is not authorization for live trading.
