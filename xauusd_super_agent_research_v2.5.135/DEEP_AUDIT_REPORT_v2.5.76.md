# Deeper corrective audit — v2.5.76

## Outcome and scope

This pass continues from the exact delivered v2.5.75 ZIP (SHA-256 6c4499c2481d19337bb5091611855467f27d06fc7efeee57715177048e25165c). CRC, exact membership and all 472 payload hashes were verified before isolated extraction. Prior audit evidence was separately hash/CRC-verified before reusing frozen replay fixtures.

The audit focuses on shared scalar/statistical helpers and nearby report, backtest, detector and drift consumers. Production corrections are confined to research_statistics.py and drift_monitor.py, plus the build identity. No feature, dependency, live execution, strategy optimization, ledger/model migration or historical evidence rewrite is included.

Final acceptance: **2,747 tests passed**, comprising 2,709 retained executed tests plus 38 new regression/control methods, on source, clean staging and a fresh extraction of the exact delivered ZIP. The evidence bundle records all gate logs, the precise patch, fixture hashes and post-test archive verification.

This is a bounded audit, not a whole-software bug-free, security, profitability or broker-fill certification. Enhancement work should remain paused pending the outstanding platform/data gates below.

## Confirmed defects and corrections

### 1. Summing accurately was not enough to calculate an accurate mean

finite_mean previously divided an already rounded math.fsum result. With u=nextafter(100,+infinity), mean([u,u,100]) incorrectly returned 100 rather than u. A completed-paper drift threshold set to u could therefore quarantine a strategy even though its correctly rounded expectancy met the threshold. Other adjacent-float inputs reproduced errors in both rounding directions.

The helper now uses standard-library statistics.mean on normalized finite float operands. This sums exact integer ratios and divides before its final float conversion; it also retains support for finite means whose gross sum overflows. Nonzero means that would convert to zero raise ValueError, while exact cancellation to zero and representable subnormal results remain valid. The nonzero check uses the shared finite sum: a sum of finite binary floats is a multiple of the smallest subnormal, so it cannot silently underflow to zero unless truly zero.

Numeric text/Decimal/Fraction inputs continue to be normalized to binary float first. This is exact-operand arithmetic for that established representation, not preservation of arbitrary input decimal precision or an arbitrary-precision output API. Display rounding is unchanged. Existing walk-forward expectancy/precision error wording is retained after a full-suite check caught an earlier generic-message mismatch; no retained assertion was weakened.

### 2. Scaling every outcome could erase or mis-round profit factor

profit_factor([1e-308,-1e308]) previously returned 0 despite positive gross gains: its common-scale normalization erased the entire winning contribution. Zero is valid for loss-only evidence, not for a positive ratio whose magnitude cannot be represented. Three ordinary adjacent-float cases also showed the scaled approach rounding the final gross ratio to the wrong neighboring float (e.g. 1.5000000000000002 instead of 1.5).

The helper now sums exact Fraction representations of normalized float gains and losses, divides those gross totals, and converts once to float. Nonzero ratio underflow and final overflow raise ValueError; no-loss None, genuine loss-only zero, representable subnormal ratios and finite ratios with individually overflowing gross totals are preserved. No epsilon, clipping, fabricated loss or replacement observation is introduced.

### 3. Shared scalar validation repeated earlier coercion gaps

The shared finite_number boundary rejected booleans and nonfinite values but could accept NumPy complex values by discarding their imaginary component and accept zero-dimensional arrays as numbers. This reached shared outcome statistics, Wilson z values and drift thresholds. Other temporal/container objects depended on incidental float-conversion behavior.

It now explicitly rejects complex, array/container and temporal inputs before conversion. Boolean/nonfinite rejection remains. Genuine real scalar adapters, numeric text, Decimal and Fraction remain supported. Native stored_number evidence remains strict to SQLite int/float; the patch does not make corrupt stored text acceptable. This is deliberate API tightening; even a complex value with zero imaginary part or a zero-dimensional numeric array is not a supported real scalar.

### 4. Drift controls were inconsistent, and unsupported means looked healthy

min_trades admitted integral floats, numeric strings, NumPy booleans and scalar arrays through int-casting/equality, while recent/baseline counts rejected genuine NumPy integers. Threshold float conversion repeated the shared scalar gaps. Drift now uses shared integer validation for all three counts and shared finite_number validation for thresholds. Count values must be genuine integers, at least one; recent must still cover min_trades. Numeric threshold adapters and the 0..100 win-rate domain remain unchanged.

Valid signed completed evidence [smallest_subnormal,-1,+1] previously produced a nonzero mean silently rounded to zero. With permissive zero thresholds, recent or baseline evidence could be reported healthy. Drift now quarantines unrepresentable completed statistics, returns unavailable metrics rather than fabricated zero and preserves the sample counts/reason. It catches the new arithmetic refusal at the consumer boundary rather than letting an exception escape the drift gate. Exact-zero completed means and representable large means retain existing behavior. Invalid evidence, UTC ordering, sparse evidence, baseline partition and nonfinite comparison safeguards remain unchanged.

## Similar-consumer checks

Shared helpers propagate the correction without duplicating formulas across reports, event backtests, legacy backtests/artifact validation, ledger summaries and detector geometry. Existing report arithmetic failure handling marks numerical_statistics_valid false and NOT_READY with unavailable metrics; event summaries refuse unsupported evidence. Four new direct consumer controls confirm those paths for mean and factor underflow. No acceptance threshold, fill/censoring rule, drawdown ordering, bootstrap sample count, Wilson formula or confidence-selection priority was retuned.

The scoped source search and retained tests cover helper consumers, not every possible runtime/external callback. A detector price may legitimately change at a representable rounding boundary. A caller relying on prior unsupported coercion must pass an explicit supported scalar instead; do not silently convert complex or corrupt stored evidence.

## Evidence and regression review

- The final 38-method test file reproduces **24 unique nonpassing methods** on v2.5.75 and has 14 passing controls. Its 116 failure entries and one error include repeated randomized/subtest assertions, not 117 independent bugs. The same final file passes after correction.
- Every prior test file is byte-identical except three build-version expectations. Static inventories preserve all retained methods/assertion calls; no removed fixture, relaxed tolerance or skipped retained test is used.
- An independent 3000-digit Decimal oracle checks 1,004 means and 970 loss-bearing factor cases from a fixed-seed exponent-spanning sample, including 49 expected range refusals. These are synthetic numerical checks, not performance forecasts.
- All **527 frozen replay cases succeed in both versions**: 245 calibration, 144 detector, 79 event, 16 tick and 43 walk-forward cases. Calibration, event and tick outputs are exactly identical. Of 144 detector cases, 143 are identical; one SMC shelf mean changes by one ULP (3002.8619999999996 to 3002.862), with only its derived ATR distance also changing. Shelf state/touches/ordering and all other fields remain identical. Its actual three operands [3002.779,3002.84,3002.967] and exact-operand oracle are included.
- The 36 ordinary walk-forward scenarios cover 108 folds. Exactly 72 raw profit-factor diagnostics change by at most two ULPs; selected thresholds, all summary/calibration/timing/boundary fields and all other diagnostics remain identical. All seven targeted prior walk-forward controls are identical. A separately instrumented replay checks all 231 walk-forward factor calls against Decimal, and the six SMC mean calls/distance formula; its complete output matches the reviewed patched replay.
- Final-stage replay output equals the reviewed patched output exactly. Frozen fixture hashes, before/after JSON, strict field-by-field review, trace inputs, scripts and logs are bundled.
- Full source, clean stage and exact-ZIP suites; Python AST; standalone/inline JS syntax; scoped direct order_send search; archive CRC/exact membership; and all post-test payload hashes are delivery gates. Scoped searches are not dynamic execution or security proofs.

## Handoff and remaining gates

Back up runtime databases, calibration/model files and research evidence before using a fresh extraction. Preserve original report/source version identities. Regenerate affected evidence deliberately where numerical boundaries matter; this release does not rewrite history or migrate models/ledgers.

The shared mean/factor fixes intentionally change wrongly rounded diagnostics, and unsupported coercion/underflow now fails explicitly. Drift quarantines unsupported completed means; research reports remain NOT_READY when statistics cannot be represented. Constant/sparse/no-loss semantics, existing strategy formulas and display rounding remain as before.

Representative real broker candle/tick replay, deployment dependency compatibility and native Windows/MT5 shadow acceptance were not available here and remain open. OHLC intrabar ordering, external feature chronology, actual data authenticity and operational error recovery are not proven by synthetic fixtures. Passing this audit does not justify enabling live trading or claim no remaining bugs.
