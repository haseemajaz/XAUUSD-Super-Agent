# v2.5.75 — walk-forward selection and fold integrity

- Selection and sparse fallback use unrounded candidate evidence, not six-place display values. Candidate diagnostic expectancy, profit factor, SEM and selection score retain measured precision. Summary/UI rounding and the existing selection/tie/fallback policies remain unchanged.
- Sample SEM is computed directly with high-precision measured operands; score arithmetic avoids recoverable intermediate overflow. Truly unrepresentable final lower bounds remain unavailable; nonzero diagnostic values that underflow to zero fail explicitly.
- Multiple-testing quantiles use normal symmetry instead of subtracting a tiny tail from 1. Unsupported underflowed tail probabilities fail explicitly, without accidental endpoint StatisticsError/OverflowError.
- Walk-forward captures normalized owned source OHLC/index/configuration before callbacks, not separately after caller mutations between runs/folds. Full input/config validation occurs even when there is no fold.
- An accepted positive validation fraction always leaves at least one validation entry bar; the decision remains inside the training window.
- Fold/count/control boundaries now share real-scalar and genuine-integer validation. Boolean/complex/array candidates and bare candidate strings are rejected; numeric-text/Decimal arithmetic and NumPy integral adapters remain supported.
- 43 new regression/control methods; 2,709 total tests passed. Prior tests are identical except three build-version expectations. Five timing/censoring controls confirm existing first-test-entry, outcome-tail and censored-evidence behavior.
- No enhancement, dependency, live-order feature, strategy/formula tuning, ledger/model migration or historical evidence rewrite.

See DEEP_AUDIT_REPORT_v2.5.75.md and VALIDATION_REPORT_v2.5.75.txt. Back up evidence, extract fresh, and keep real broker replay/native Windows/MT5 shadow validation as open gates.
