# Pre-enhancement audit — v2.5.67

## Scope and baseline
This pass audits shared candle feature extraction and the 40 local candle rules in candle_logic.py, with review of candle-matrix, analysis-export, price-action and ledger consumers. It does not certify the whole software or broker integration.

The delivered v2.5.66 archive SHA-256 was `8ce66ef9649992023a52d44d81c8223dc17b97252d52d8b7913377a97a8fc255`. ZIP CRC, exact membership and all 432 manifest payload hashes were verified before extracting an isolated working copy. The preceding release reports 2,254 passing tests; all retained tests were rerun in the patched build.

## Reproduced defects and corrections
| Finding | Reproduction | Correction |
| --- | --- | --- |
| Synthetic range and tiny-body floors distort evidence | A full-body candle with range 1e-14 became a Doji rather than a bullish Marubozu; tiny hammers lost rejection status | Return measured range; explicit zero-range ratios; compare rejection proportions without arbitrary price epsilon |
| Pin-bar threshold addition absorbs a small range | One-ULP range at a large finite price rounded the threshold to the close, suppressing both bullish and bearish pin bars | Compare normalized close position directly |
| Body midpoint sums overflow | Finite large candles produced infinite midpoint and incorrect Piercing Line, Dark Cloud Cover, Morning/Evening Star decisions | Form midpoint from the lower endpoint plus half the endpoint difference |
| Real scalar contract is incomplete | Boolean, size-one array and NumPy complex inputs could be coerced into prices; huge integer conversion leaked OverflowError | Reject non-real/nonscalar/boolean values and normalize conversion failures to ValueError |
| Prior trend context is not fully validated | Invalid oldest consumed OHLC row could escape checks; valid string prices failed subtraction | Validate/capture all six consumed local rows once and use captured numeric closes throughout |
| Input shape failures are opaque | Duplicate OHLC columns and non-DataFrame inputs fail inconsistently | Explicit DataFrame and unique OHLC-column contracts |

30 new regression methods on v2.5.66 produced 18 failures, 3 errors and 9 passes. Cases overlap; these are not 21 independently counted production bugs. The patched full suite passes 2,284 tests: 2,254 retained plus 30 new. Original assertions/fixtures are retained; three prior test files only update expected build identity.

## Behavior and compatibility
- All 40 rule names, scores, percentage thresholds and previous-trend lookback remain unchanged. Numeric strings and Decimal prices remain supported. None/empty frames still mean no local evidence.
- Zero range is now exactly zero in shared features and newly recorded ledger rows, rather than a fabricated 1e-12. Body/wick proportions are explicitly zero; a flat candle cannot become a directional rejection. Existing persisted history is NOT repaired or migrated.
- Zero-body wick/body reason text declares the undefined denominator; non-finite diagnostic ratios are not emitted as numeric evidence.
- The existing Four-Price Doji tolerance of range <= 1e-10 is deliberately retained as a rule policy. Consequently, it remains price-scale-dependent and may overlap another pattern at tiny scales. No blanket all-rule scale invariance is claimed.
- Only the latest six rows are captured/validated by local rules; unused older rows and unrelated columns are outside this function's contract. Caller-level full-frame validation remains necessary.
- Capturing owned features prevents repeated reads during rule evaluation, but does not make copying atomic against concurrent mutation of original data.
- Direct rule evaluation remains historical and index-agnostic. It does not establish timezone, freshness, nominal closure or broker-finalized bars; candle-matrix/live-readiness callers retain those gates.
- Calculations use binary64 prices. Differences below input float resolution cannot be recovered. Scores are heuristic evidence, not calibrated win probabilities.

## Remaining gates before enhancements
1. Replay frozen ordinary, flat, tiny-range and boundary candles through old/new builds to review changed research outputs and persisted candle features.
2. Validate on the intended Windows/MT5 broker, covering reconnects, rollover/DST, spread spikes and stale feed behavior. This Linux audit is not native broker/demo-fill testing.
3. Other modules retain their own epsilon/rounding policies (including candle-matrix range position and price-action normalizations); those were reviewed as consumers, not comprehensively rewritten or certified in this pass.
4. Keep data/calendar/risk qualification and actual broker executable fills separate from local candle heuristics. No profitability, bug-free software or safe live trading claim is made.

No new strategy, order execution, database migration, automatic historical correction or risk-policy change was added. Schemas remain web/paper/tracker 4/3/3, OHLC manifest 1, Monte Carlo 1, research identity 2 and cache-binding 1. Static direct order_send scans are scoped and do not exclude every dynamic path.

See VALIDATION_REPORT_v2.5.67.txt. Back up state, use a fresh extraction and avoid concurrent processes sharing writable scanner data. Enhancements remain paused pending replay and broker shadow evidence.
