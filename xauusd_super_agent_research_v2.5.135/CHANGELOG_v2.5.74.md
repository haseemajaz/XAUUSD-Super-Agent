# v2.5.74 — calibration admission, uncertainty and numerical consistency

- Attached calibration providers must return a real probability; None cannot bypass min_calibrated_probability. Lower-bound mode requires an uncertainty estimate and cannot silently fall back to a point predictor.
- Estimate point/lower/optional upper bounds and optional win counts are checked for finite scalar values and internal ordering/count coherence before candidate admission. Minimal custom estimates remain supported; unknown sample support remains blocked by the existing evidence floor.
- Finite extreme priors/z use high-precision Wilson arithmetic rather than overflowing intermediate 2*n/4*n products. Fractional-prior interpretation, six-place outputs, default z and its existing finite-square domain remain unchanged.
- Calibrator construction, fit, prediction, uncertainty settings and scoring metrics use shared real-scalar validation. Integral sample/group thresholds reject booleans and fractional/integral floats. Numeric text/Decimal arithmetic and genuine integral NumPy count adapters remain supported.
- Binned fits stage all bins before publishing state and validate current configuration first. Persisted/in-memory probability checks enforce [0,1] independently of rounding tolerance.
- Calibrated-EV ranking uses exact-operand Decimal arithmetic so cost-ratio overflow/NaN cannot select an invalid first candidate. The existing nominal-EV formula, cost inputs and reward clamp remain unchanged.
- Tick replay rejects nonzero R/excursions that underflow to zero, matching event-replay evidence precision policy; real zero and representable tiny returns remain supported.
- 46 new regression/control methods; 2,666 tests passed on source, clean staging and exact ZIP extraction. Only three prior build-version expectations changed.
- No enhancement, new dependency, live-order ability, strategy tuning, ledger schema/history change or persisted-model migration.

See DEEP_AUDIT_REPORT_v2.5.74.md and VALIDATION_REPORT_v2.5.74.txt. Back up evidence and extract fresh. Real broker replay and native Windows/MT5 shadow validation remain open gates.
