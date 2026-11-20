# Deeper corrective audit — v2.5.74

## Outcome and scope

This pass continues from the exact verified v2.5.73 ZIP, focusing on calibration producers/consumers, uncertainty-based admission, candidate ranking and a matching tick-outcome precision gap. Baseline CRC, exact membership and all 464 payload hashes were checked before isolated extraction.

Final acceptance is **2,666 passing tests: 2,620 retained plus 46 new regression/control methods**, on source, clean staging and a fresh extraction of the exact final ZIP. The accompanying evidence contains the final archive identity and post-test payload verification. No enhancement, dependency, live-order feature, strategy optimization, ledger schema/history rewrite or automatic model migration was added. This is a bounded corrective audit, not a whole-software bug-free, security or profitability certification.

## Findings and corrections

### 1. Missing calibration evidence could bypass an admission requirement

A custom predictor returning None with a sufficient sample count reached selection without satisfying a positive min_calibrated_probability requirement: the comparison was conditional on probability not being None. Separately, calibration_probability_mode="lower_bound" silently used a point-only predictor when no estimate was available, overstating the meaning of that admission mode.

An attached provider must now return a finite real point probability in [0,1]. Lower-bound mode requires an estimate with a real lower bound; a point-only or None-estimate fallback is rejected with ValueError, not relabelled as uncertainty evidence. Point mode retains valid point-predictor and None-estimate-to-valid-point fallback adapters. No-provider training behavior and the existing minimum selected-bin sample floor remain unchanged. This does not authenticate a provider or establish its statistical validity.

### 2. Contradictory provider estimates were accepted

Selection previously checked the point and selected lower bound individually, without checking their relationship, the returned upper bound or optional win count. A lower bound above the point, an upper bound below it, malformed optional upper fields, or wins exceeding total could enter research evidence.

Selection now validates point/lower coherence and any supplied upper bound/win count. Counts retain the existing native nonnegative integer contract. Lower bounds must be in [0,point]; supplied upper bounds must be in [point,1]; supplied wins must be integral and in [0,total]. Minimal custom estimates with point/lower/total remain supported without inventing an upper bound. In point mode, an explicitly unavailable lower bound may remain unavailable; lower-bound mode cannot accept it. These checks establish internal consistency, not the confidence level, coverage, source provenance or sample independence of a custom estimate.

### 3. Extreme finite Wilson inputs produced an interval excluding the point

For prior_wins=9e307, prior_total=1e308, no observed rows and z=1e154, the prior point is 0.9. The old Wilson arithmetic overflowed its intermediate 2*n and 4*n products and reported [0.3,0.6], excluding that point. All supplied scalar inputs and z squared were finite.

The same fractional-prior Wilson formula is now evaluated with exact float-operand Decimal arithmetic and a local high-precision context. The corrected rounded interval is **[0.408452,0.991548]**, matching an independent algebraic high-precision oracle. Smoothed-bin probabilities and validation use the corresponding measured-operand arithmetic. Six-place probability/bound outputs, default z=1.644854, prior semantics and rejection of nonfinite squared z remain unchanged. This is not a new interval method or confidence-level setting. Prior mass does not become observed support: zero observed rows still have total=0 and fail the default trade-admission evidence floor.

### 4. Scalar-validation inconsistencies reached related calibration paths

Calibrator edges/priors, fit/predict confidence, z and metric probabilities used float() coercion inconsistently. NumPy complex values and zero-dimensional arrays could be accepted, NumPy booleans could become parameters, and huge invalid integer confidence could escape as OverflowError instead of the declared ValueError. Sample/group count checks also admitted integral floats and NumPy booleans.

Consumed arithmetic fields now use the existing shared real_number adapter. Numeric text/Decimal arithmetic remains supported; bool/complex/temporal/container/array values do not become arithmetic evidence. Sample/group thresholds use the shared integer helper, supporting genuine integral scalars such as np.int64 while rejecting booleans and floats, including 1.0. This is an intentional stricter discrete-parameter boundary, not a change to sample thresholds. Binary outcome interpretation and scoring rules, including existing log-loss clipping, are unchanged.

### 5. Invalid refit configuration and rounding tolerance weakened model integrity

Binned fit() did not validate a publicly mutated configuration before replacing its bins. A negative mutated prior_total could publish nonsensical bins. Separately, the existing probability-equality tolerance admitted slight negative/above-one stored probabilities when the expected probability was exactly 0/1.

Fit now validates a normalized configuration snapshot, computes all new bins locally and publishes only after successful completion. A failed refit preserves its existing bins and fitted_through; it does not undo arbitrary configuration mutations performed by caller code before the call. Probability validation now explicitly requires [0,1] in addition to the retained numerical-consistency tolerance. Duplicate-key/nonfinite JSON rejection, model round-tripping, atomic-save behavior and historical formats remain unchanged. There is no signature, authentication or historical model repair; retain originals and refit from reconciled source rows when necessary.

### 6. Candidate ranking could use NaN as an accidental first-row winner

The nominal calibrated-EV cost ratio could overflow for finite cost/risk inputs. At probability=1, a zero loss weight multiplied by Infinity became NaN. Python max() can retain that first candidate rather than compare its intended EV to a later viable candidate. The regression probe contrasts a tiny-risk first plan with a large-price plan having positive nominal EV; the old selector chose the tiny-risk row, the patched selector chooses the intended second row.

The existing nominal formula is now evaluated with Decimal operands through ranking, avoiding intermediate Infinity/NaN. Stable input-order tie behavior is retained. This remains the existing **nominal selection proxy**, not realized fill EV: its spread/slippage inputs and nonnegative net-reward clamp are unchanged, and it does not add commission, liquidity, variable-spread prediction or broker fill modelling. No strategy/threshold retuning was introduced. Uncalibrated research training retains its existing confidence-based fallback behavior.

### 7. The event-replay underflow correction had a tick-replay peer

A SELL tick replay with entry 1e-308, stop 1e308 and target 5e-309 could finish with a positive pnl_price but pnl_r=0. A censored position could similarly lose a nonzero measured excursion. The prior finite-only check considered those underflowed zeros valid, unlike the corrected event replay.

Tick outcome ratio validation now rejects a nonzero numerator whose R representation becomes zero, while retaining finite representable tiny ratios and genuine zero returns/excursions. The policy is explicit failure rather than a fake flat outcome, clipping or epsilon. Bid/ask ordering, limit/market exit rules, timestamps and censoring semantics are unchanged. No broker execution path is added.

## Validation and comparison evidence

- Final baseline reproduction: **46 methods; 28 unique nonpassing, 18 passing controls**. Its 51 failure entries and three error entries include repeated subtests; these are not 54 separate production bugs.
- The initial targeted patch left three edge-scalar checks failing because one constructor conversion site was missed; that site was corrected before release. Intermediate and final logs are included rather than discarded.
- All 2,620 prior executed tests are retained. Only three build-identity expectation files change. Byte/AST inventories verify preserved prior methods/assertions/fixtures and no relaxed tolerance.
- Frozen synthetic calibration comparison: **245 cases**. All 240 ordinary grid cases and three hierarchical fallback cases are identical; the tiny-prior extreme control also remains identical. Only the reproduced large-prior Wilson interval changes, as checked by an independent oracle.
- Adjacent replays are identical: **144 detector, 79 event-execution and 16 tick-execution cases**. Combined comparison coverage is **484 cases: 483 unchanged, one intended Wilson correction**. Regression methods separately cover invalid provider protocols, rank failures, malformed scalar inputs, model mutation and ratio-underflow failures.
- Calibration comparison rows are deterministic arithmetic controls, sometimes scored on their fitted synthetic rows; they are not out-of-sample forecast-performance evidence. No probability quality, strategy profitability or broker-fill claim follows from them.
- Complete source, clean-stage and exact-final-ZIP suites, Python/JS syntax, scoped direct order_send-call search, ZIP CRC/exact member set and all post-test payload hashes are checked. Static call searches do not prove absence of dynamic calls or security vulnerabilities.

## Handoff and remaining gates

Back up runtime databases, calibration files and research evidence. Use a fresh extraction; do not silently overwrite original models or old rounded outcomes. No data migration/history repair is performed. Callers using lower-bound mode must supply uncertainty estimates rather than point-only adapters; callers using 1.0/boolean sample counts must normalize them to genuine integers deliberately.

Enhancements should remain paused pending representative real broker candle/tick replay and native Windows/MT5 shadow acceptance. Those data/environment checks were not available here. Calibration chronology and source-data authenticity remain caller-controlled; OHLC intrabar ordering remains ambiguous. The passing tests establish the described correction boundaries, not absence of every possible bug.
