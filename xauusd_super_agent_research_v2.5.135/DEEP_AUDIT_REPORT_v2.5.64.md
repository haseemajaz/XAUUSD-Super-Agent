# Pre-enhancement audit — v2.5.64

## Scope
This pass examines the moving-average/RSI research dashboard, its related precision-sensitive arithmetic and the frame/batch boundary. It does not certify all software bugs removed, closed-candle provenance, native platform equivalence, broker readiness or profitability.

## Verified baseline
v2.5.63 archive SHA-256: `5270b85c3b9105c6f67121e4b25f2d2e9ef88a70be3d1c9a4597f1a2090a05a1`.
Archive CRC, exact membership and all 420 manifest payload hashes verified before an isolated copy was created. Baseline complete suite: 2,131 tests passed.

## Reproduced defects and related corrections
| Finding | Reproduction/mechanism | Resolution |
| --- | --- | --- |
| Precision affects classification | Monotonic prices multiplied by 1e-15 turned adaptive BULLISH into MIXED as MA prices rounded to zero | Preserve raw computed price values before comparisons and exports |
| Unit-dependent normalization | A unit-normalized slope of 1 became approximately 0.000005 under scale transformation; efficiency and distances also changed | Use validated positive ATR and actual variation rather than fixed 1e-9 floors |
| Non-finite High silently accepted | Replacing High with NaN still returned a positive estimated ATR | Validate OHLCV before readiness/calculation; reject non-finite ATR instead of disguising it |
| Overflow loses volume weighting | Large finite, nonuniform volumes changed VWMA from approximately 349.6327 to the unweighted 349.5 | Scaled weighted windows; fallback only for genuine zero volume |
| WMA overflow with finite prices | Constant 1e307 prices overflowed raw weighted sums | Pre-normalized weights keep this finite mean representable |
| Premature score quantization | Three-decimal slope output was consumed by score threshold comparisons | Keep scored EMA slopes unrounded |
| Divergence loses evidence | Price evidence forced to cents; strength price term used max(left price,1) | Preserve price values and use true relative price movement |
| Invalid/unowned analysis inputs | Bad geometry, volume, indexes, labels or malformed short frames could be ignored or used; later caller changes could affect another timeframe | Owned validated inputs and whole-batch capture before evaluation |

KAMA efficiency uses scaled changes/variation to avoid the analogous raw rolling-sum hazard. HMA continues to use its original WMA composition and KAMA retains its smoothing constants. Some extreme combinations remain unrepresentable; those are rejected rather than emitted as NaN/Infinity or a false zero weighted price.

## Test coverage
38 new regression methods cover precision, scaled classification/score/slope/efficiency/distance, independent VWMA reference, large weights/prices, true zero-volume/zero-range policies, divergence evidence, invalid OHLCV/index/types/labels, readiness, numeric text, timezone normalization, immutability and whole-batch capture.
Baseline new tests: 29 failures, 2 errors and 7 passes. These are overlapping cases, not 31 independently counted production bugs. Patched focused tests pass all 38. An additional adversarial VWMA underflow smoke verifies explicit rejection.

Full suite comprises 2,131 retained tests plus 38 new tests. No existing test assertions or fixtures were weakened; three existing files change only expected build identity. See VALIDATION_REPORT_v2.5.64.txt for source/stage/archive results, syntax and integrity checks.

## Remaining gates and limits
1. No native Windows/MT5, intended broker, demo fills, reconnect/rollover/DST or long broker soak has been tested in this Linux audit. Frozen old/new dashboard and signal replay remains required.
2. OHLCV/index validation is not timeframe-cadence, missing-interval, finality, future-cutoff, broker identity or volume authenticity attestation. Empty/insufficient aggregates and the existing true-zero-range ATR proxy remain unchanged.
3. Copying separates subsequent caller changes; it is not an atomic snapshot against mutation during copying, nor a cross-process concurrency guarantee.
4. Supported-label checks now reject unknown labels instead of assigning generic weight. Malformed short data rejects before readiness. External callers must handle ValueError and retain last-known-good state as appropriate; scan-cycle behavior needs native shadow testing.
5. Pivot confirmation, plateau handling, divergence age/expiry and failure-swing semantics were not redesigned. Historical ribbon compression still uses the existing current-ATR normalization policy; this is not a redesign of historical volatility evidence.
6. Some dimensionless display metrics remain rounded, and browser display formatting remains unchanged. Arithmetic corrections can change states and scores despite unchanged periods/thresholds; research context is not trade approval or calibrated probability.
7. Private numerical helpers are not independently certified input/provenance boundaries; the validated public row/batch path is the supported contract.

Database schemas remain web/paper/tracker 4/3/3, OHLC manifest 1 and Monte Carlo 1. No migration, history repair, execution call or new strategy was added. Static absence of direct order_send calls is a scoped check, not proof against every dynamic execution path.

Keep enhancements paused pending replay and broker shadow evidence. Back up existing data and extract fresh; do not run multiple scanner processes against shared writable state.
