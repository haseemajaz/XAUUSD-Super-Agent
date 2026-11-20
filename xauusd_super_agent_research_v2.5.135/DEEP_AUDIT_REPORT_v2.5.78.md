# Deeper corrective audit — v2.5.78

## Outcome and scope

This pass continues from the exact delivered v2.5.77 ZIP, SHA-256 f4e147b3d4c6eb8ad95af71b8f2fbc6c21c2dbaac7929aa805c8fb1a3fe5e010. CRC, exact membership and all 480 baseline payload hashes were verified before isolated extraction. Prior audit evidence was separately hash/CRC-verified before reuse of frozen fixtures.

Production logic changes are limited to simulation_contract.py and the Monte Carlo median calculation in backtest.html, plus build identity. No new dependency, enhancement, strategy tuning, live execution, model/ledger migration or historical evidence rewrite is included.

Final acceptance: **2,830 tests passed** on source, clean staging and a fresh extraction of the exact final ZIP: 2,787 retained executed tests plus 43 new regression/control methods. The evidence bundle records the exact patch, reproduction logs, oracle outputs, fixture hashes and post-test package verification.

This is a bounded corrective audit, not whole-software bug-free, security, profitability or broker-fill certification.

## 1. Recoverable arithmetic failures changed simulated capital

The old transition evaluated balance*(risk_pct/100) first, multiplied the rounded amount by an outcome R, and added it to balance. It could erase an intermediate amount even though the final balance was representable. With initial balance 1e-308, risk_pct=1e-300 and an assumed winning R=1e308, it reported unchanged 1e-308 instead of the correctly rounded 1.0000009999999999e-302. A separate risk-fraction underflow example produces a visible one-ULP gain that was also lost.

It could also refuse a finite debt balance because an intermediate negative change overflowed. Starting at 1e308 with 100% risk and loss R=-2 gives a change of -2e308 but a representable final balance of -1e308. The old code failed before the subtraction could recover that result.

The same two-point fixed-fraction formula is now evaluated as b*(1+risk_pct*R/100), preserving normalized binary64 operands in a local 4000-digit Decimal context and converting only the final per-step balance to binary64. Growth factors are computed once per run. The reader uses the same transition calculation rather than a divergent duplicated arithmetic path.

This intentionally corrects some ordinary path values by small rounding differences, not only extreme inputs. It is not a new return model, strategy optimization or arbitrary-precision account ledger: capital is still rounded to binary64 after each trade. A genuinely unrepresentable final balance raises ValueError. Final rounding can still produce zero where mathematically appropriate at binary64 resolution; zero/nonpositive balances follow the existing absorbing policy, with debt retained rather than clamped. No epsilon, fake risk amount or silent clipping is introduced.

Random branch probabilities, seed handling, sample-index selection, draw-on-positive-balance protocol, workload limits and terminal-balance-below-half-initial risk definition remain unchanged. Corrected absorption can naturally affect later draw consumption; there is no promise that every old numerical trajectory is bit-identical.

## 2. Percentile interpolation could invent zero or unordered constant summaries

The old interpolation rounded each endpoint times its float weight before summing. Median([smallest_subnormal,smallest_subnormal]) became zero despite all retained balances being positive. Negative subnormals lost their sign/value similarly. Constant ordinary/huge populations could produce slightly unequal percentiles solely from different weight rounding.

This reached a normal deterministic configuration: 100% wins, win R=0.1234567, loss R=-0.7654321, 55 trades, two simulations and 7.3% risk. All simulations have the same terminal balance, yet the old producer emitted unordered percentiles and its own artifact reader refused the result. Two seed variants reproduce that failure.

Ranks and linear interpolation now use exact Fraction arithmetic for the normalized percentile argument and endpoint floats, with a single final conversion. Constants remain constant; signed-extreme interpolation does not overflow an unnecessary difference. Empty populations and invalid percentile domains fail explicitly. The intended linear empirical quantile definition and p5/p25/p50/p75/p95 fields are unchanged; no confidence-distribution assumption is added.

## 3. Fully observed outcomes did not corroborate simulation summaries

The v1 reader checked declared model semantics, sampled path transitions, absorption and metadata, but did not compare summaries to retained terminal observations even when every simulated path and its terminal state were present. A fully retained two-simulation packet ending at 400 could claim all percentiles equal one, zero profit probability or 100% terminal half-balance risk and still pass.

The reader now checks all quantiles and displayed profit/terminal-risk percentages when it has the complete terminal population: all simulations are retained and each curve either reaches the requested trade horizon or is already nonpositive/absorbed. This also covers complete populations absorbed before the 50-trade display cap.

Positive prefixes beyond the display cap and samples from more than ten simulations are not treated as a complete population. Those cases, and the separate untyped legacy packet path, retain their existing limited compatibility checks. No unseen terminal values or missing paths are invented; no expensive stochastic rerun is used to pretend source authentication.

Quantile comparisons use the existing reader-style 1e-12 relative precision allowance for historical arithmetic, with no absolute tolerance that could substitute zero for a positive subnormal. Probability fields must equal the one-decimal percentages from observed terminal counts. The risk remains terminal balance below half initial, not path-level ruin/drawdown.

The shared reader reaches completed backtest packets, saved-file reads and memory HTTP results. New consumer tests reject contradictory summaries without rewriting saved files or silently falling back from bad memory to valid disk. Accepted/rejected caller payloads remain unmodified.

## 4. The chart repeated the same subnormal midpoint bug

The pointwise displayed-sample median halved both middle values before adding them, so two identical tiny positive/negative balances could be plotted as zero. It also mis-rounded some adjacent subnormal pairs.

It now adds before halving when the sum is finite, and halves first only when the same-sign finite sum overflows. That preserves tiny pairs while avoiding huge-pair overflow. Three Node regressions run the actual renderMC function against six direct subnormal pairs and a 106-pair extreme/seeded corpus using an independent Fraction midpoint oracle. Labels still say displayed-sample median, not population median; odd samples, missing-point omission, formatting and horizon policy are unchanged.

## Regression and independent evidence

- Final baseline reproduction: **43 methods, 28 unique nonpassing and 15 passing controls**. Its 34 failure entries and eight errors include repeated subtests; they are not 42 independent production bugs. The exact final file passes after correction. Earlier 40-method probes/logs are retained for provenance.
- Every retained test is byte-identical except three build-version expectations. Static inventories preserve methods/assertions and fixtures without tolerance relaxation or skipped retained tests.
- All **707 prior frozen cases** are successful and identical in both releases: 245 calibration, 144 detector, 79 event, 16 tick, 43 walk-forward and 180 timed-artifact cases.
- The additional **150 simulation pairs** include 144 ordinary settings and six targeted extremes. The baseline succeeds on 144; the patched build succeeds on 149. One genuinely unrepresentable final-overflow case is intentionally refused in both builds. Thus total scope is **857 scenario pairs**, with 851 baseline successes and 856 patched successes, not 857 passes.
- All 149 patched simulation outputs exactly match an independent Fraction per-step path oracle, 4000-digit Decimal percentile interpolation and exact-rational terminal half-balance comparison. No numeric tolerance is used for that replay oracle. Of 144 ordinary cases: 77 are identical, 65 have corrected numeric path/quantile fields and two former unordered-percentile errors are corrected. Ordinary probabilities and all nonnumeric/model/sampling/settings fields remain unchanged.
- Five finite targeted cases verify recoverable amount/fraction underflow, recoverable finite debt and positive/negative subnormal constants. The sixth verifies explicit final-range refusal. Raw producer packets are retained even when the old reader refuses them.
- A separate exponent-spanning review checks 1,000 transitions: 955 finite results match the independent Fraction reference and 45 expected final-range refusals occur. All 300 independently interpolated percentile cases match Decimal references.
- A maximum-budget smoke run executes and counts **5,000,000 actual RNG draws/steps** with a hand-checkable zero-return population at the unchanged workload limit. It completes with correct constant balances and reader acceptance. Recorded timing is informational, not an all-workload latency/performance certification; higher-precision arithmetic adds overhead.
- Final-stage outputs equal reviewed patched outputs exactly. Frozen settings/fixture hashes, raw before/after JSON, strict review scripts and all oracle results are bundled.
- Full source/clean-stage/exact-ZIP suites, Python AST, standalone/inline JS syntax, scoped direct order_send search, ZIP CRC/member equality and post-test payload hashes are delivery gates. Scoped searches are not dynamic execution or security proofs.

## Compatibility, handoff and remaining gates

Public Monte Carlo parameters, native JSON packet fields and v1 model semantics remain. Regenerated paths/quantiles can differ from old rounded arithmetic. Some old invalid or recoverably flat packets now fail validation; preserve their provenance and regenerate deliberately from source settings rather than editing them into apparent readiness. Partial population samples are not independently authenticated summaries, and a mathematically self-consistent fabricated packet can still pass. Configuration hashes and seeds are not signatures.

Back up runtime databases, models and research evidence, then use a fresh extraction. No stored history is rewritten or migrated. Live-server backtesting remains disabled and no live-order capability is enabled.

Representative real broker candle/tick replay, deployment dependencies and native Windows/MT5 shadow validation remain open gates. These synthetic numeric controls do not establish fill quality, forecast calibration, data authenticity, external chronology or absence of every remaining bug. Keep enhancements paused until those acceptance gates complete.
