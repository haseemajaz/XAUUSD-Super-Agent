# Deeper corrective audit — v2.5.75

## Outcome and acceptance scope

This pass continues from the exact delivered v2.5.74 ZIP, focusing on walk-forward candidate selection, fold ownership, extreme arithmetic and completed/censored accounting. The baseline checksum, CRC, exact ZIP membership and all 468 payload hashes were verified before isolated extraction. Prior evidence was recovered and checksum-verified for reuse of frozen comparison fixtures/tools.

Final acceptance: **2,709 tests passed: 2,666 retained plus 43 new regression/control methods**, on source, clean staging and a fresh extraction of the exact final ZIP. The evidence bundle records the checksum, exact archive contents and post-test payload verification. No enhancement, live-order feature, dependency, selection-formula optimization, ledger/model migration or historical evidence rewrite was added.

This is a bounded corrective audit, not a whole-software bug-free, security, strategy-performance or broker-fill certification.

## Reproduced defects and corrections

### 1. Display rounding could choose the wrong threshold

Walk-forward candidate diagnostics rounded lower bounds, profit factors, expectancies and standard errors to six places before ranking. Eligible candidates with constant returns 2.1e-7 versus 2.4e-7 both published score zero, so an input-order tie chose the first threshold despite its strictly lower score. The sparse-fold fallback similarly compared rounded expectancy and selected the wrong equal-support candidate.

Candidate evidence now retains measured precision through ranking and raw diagnostics. The existing eligible priority remains lower bound, then profit factor, then support; sparse fallback remains support, then expectancy. Input-order ties and the existing treatment of unavailable profit factor remain unchanged. Aggregate train/test summaries retain their historical display rounding. This intentionally changes raw candidate_diagnostics numeric precision, not the selection formula or minimum trade floor. Old reports are not rewritten; regenerate from preserved inputs where precision affects a decision.

### 2. Recoverable arithmetic overflow discarded valid selection evidence

A candidate with returns [-7e307,1.7e308] has finite total, mean, SEM and final default lower bound, but the old z*SEM multiplication overflowed before subtraction recovered the finite result. It was marked ineligible, allowing a worse candidate to win. Separately, returns [-1.7e308,1.7e308] have an unrepresentable sample standard deviation but a finite SEM of 1.7e308. The old stdev()/sqrt(n) sequence could raise OverflowError before computing the finite SEM and valid score for an accepted alpha.

The same sample SEM is now formed directly as sqrt(sum((x-mean)^2)/(n*(n-1))) with exact float-operand Decimal arithmetic and a local high-precision context. Mean and lower-bound arithmetic remain in that context until final reporting conversion. An independent two-observation identity, SEM=abs(x1-x2)/2, verifies the extreme score/SEM regression.

Singleton uncertainty remains unavailable. A truly unrepresentable final lower bound remains unavailable and follows the existing exposed fallback policy, rather than being clipped into eligibility. Nonzero diagnostic mean/SEM/score values that cannot be represented without underflowing to zero fail explicitly with ValueError; genuine zero remains valid. No epsilon, fabricated observation or substitute uncertainty is introduced.

### 3. A tiny valid alpha hit an accidental normal-quantile endpoint

The accepted familywise_alpha=1e-30 with two declared trials produced 1-alpha/trials rounded to exactly 1. NormalDist.inv_cdf then raised at the endpoint instead of providing the finite intended quantile. Very large trial counts could also trigger conversion overflow while forming the tail.

The equivalent symmetry form -NormalDist.inv_cdf(alpha/trials) avoids that cancellation. Decimal division precedes float conversion of the tail; if a positive tail itself cannot be represented, the call fails explicitly with a precision/domain ValueError. Declared-trial floors, alpha domain, correction formula and reported six-place z precision remain unchanged. This does not introduce a new confidence level, distribution, multiple-testing policy or claim of valid independence assumptions.

### 4. Per-run snapshots did not protect the entire walk-forward experiment

Each EventBacktester already owned its consumed frame, but run_walk_forward kept the caller's original frame between runs/folds. A callback retaining that reference could change later test/fold prices after an earlier training run began. The direct reproduction sees both 100 and caller-mutated 110 in later histories under the old build, versus captured 100 throughout under the patched build.

Walk-forward now captures a normalized owned full source frame/index and normalized configuration before any callback. Source/configuration validity is checked even when the dataset yields no folds. An invalid future row is rejected before callbacks rather than after earlier work or silently ignored outside complete folds. Numeric-text OHLC is normalized on the owned copy, without changing the caller frame.

This boundary protects consumed source OHLC and normal configuration from caller-reference mutation; it is not a sandbox for malicious Python callbacks or a general deep-copy guarantee for object-valued metadata/external feature closures. Callback-supplied signals, source provenance, close/finality/cadence and external context remain caller responsibilities.

### 5. A positive validation fraction could leave no validation entry

For an eight-row training window and selection_validation_fraction=1e-30, 1-fraction rounded to 1. The old boundary became len(train), leaving no permissible nested validation decision even though a positive fraction was accepted. The report exposed the final training source row rather than the decision before an available validation entry.

Validation entry start is now bounded to the last training row, so any accepted positive fraction leaves at least one potential validation entry bar. Its decision is no later than the penultimate training source row. Ordinary boundary arithmetic and warmup rules remain unchanged. This is a numerical empty-window correction, not a new validation-size hyperparameter or an increase to the declared sample count.

### 6. Fold and wrapper controls repeated previously fixed scalar gaps

Fold lengths/steps and run controls admitted integral floats, NumPy booleans or scalar arrays, or leaked incidental TypeError/OverflowError. Complex/array/bool confidence candidates could be coerced, and confidence_candidates="70" could be interpreted as separate "7" and "0" thresholds. Wrapper arithmetic also used unnormalized numeric adapters.

The wrapper and chronological_folds now share existing real_number/integer helpers and normalized configuration validation. Count arguments require genuine integer scalars; bool/complex/array/container arithmetic is rejected. Numeric-text/Decimal arithmetic, numeric candidate generators and genuine np.int64 discrete inputs remain supported. Bare string/bytes candidate containers and non-iterable candidate inputs fail explicitly. These are intentional stricter API boundaries: 8.0 is not a fold length and True is not a threshold/count.

## Completed versus censored evidence: verified, not retuned

Five new integration controls exercise the real EventBacktester/calibrator path and confirm existing behavior:

- The final training close may generate a next-open entry on the first test bar.
- Post-test tail bars may resolve outcomes but never generate test decisions.
- An incomplete test horizon remains censored, not a loss, and supplies no resolved calibration-scoring row.
- A complete outcome tail can resolve a target without using a future decision.
- Censored training rows supply no observed calibration samples.

No fill policy, censoring classification, training/test decision cut-off or summary win/loss denominator was changed by this pass. These controls do not make OHLC intrabar ordering observable or prove absence of every possible feature leak.

## Validation and independent replay review

- Final baseline reproduction: **43 methods, 24 unique nonpassing and 19 passing controls**. Its 35 failure entries and eight error entries include repeated subtests; they are not 43 independent production bugs. Final targeted tests all pass.
- Every prior test is retained. Only three build-version expectation files change. Byte/AST inventories verify no removed methods/assertions/fixtures or relaxed prior tolerance.
- All **484 prior comparison cases** are identical: 245 calibration, 144 detector, 79 event and 16 tick cases.
- **36 ordinary walk-forward scenarios cover 108 folds.** Selected thresholds, aggregate train/test summaries, calibration, timing/boundaries and all non-diagnostic fields are unchanged. Raw diagnostic differences are within prior six-place rounding precision; they are intentionally no longer used as rounded selection operands.
- **Seven targeted walk-forward scenarios** verify score/fallback precision, recoverable score/SD overflow, tiny alpha, tiny validation fraction and source mutation. The old build errors on two; all seven succeed after correction. Three targeted selections intentionally change to the mathematically intended threshold. Combined comparison scope is 527 scenario pairs, not 527 baseline passes.
- Frozen source hashes, normalized before/after outputs, independent two-point SEM/score assertions and the review script are included. Synthetic fitted/selection rows are arithmetic controls, not out-of-sample probability quality or strategy-performance evidence.
- Complete source, clean-stage and exact-final-ZIP suites, Python AST, standalone/inline JS syntax, scoped direct order_send-call search, archive CRC/member/hash checks and post-test payload verification are recorded. A scoped call-site search is not a dynamic/security proof. A targeted search found the normal-quantile/selection-score path only in walk_forward; no other matching source consumer required the same patch.

## Handoff and remaining gates

Back up runtime databases, calibration files and research evidence, then use a fresh extraction. Raw candidate diagnostic precision and discrete-argument validation are intentional API corrections. Do not silently rewrite or treat old rounded reports as identical new evidence; preserve their source/version and regenerate deliberately where needed. No automatic history/model migration is performed.

Enhancements should remain paused pending representative real broker candle/tick replay and native Windows/MT5 shadow acceptance. Neither gate was available here. Source-data authenticity, research chronology/independence assumptions, external feature closures and OHLC intrabar ambiguity remain explicit limitations. Passing these tests establishes the described correction boundaries, not absence of every possible bug.
