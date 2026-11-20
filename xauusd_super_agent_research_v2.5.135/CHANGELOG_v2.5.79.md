# v2.5.79 — health and risk validation boundaries

- Health thresholds and cycle timings now reject booleans, complex numbers, arrays, temporal values and non-finite/unrepresentable scalars. An invalid cycle cannot clear the error streak or replace prior latency evidence.
- Only omitted/None tick timestamps use the current clock. False/zero/empty values cannot fabricate freshness; tzinfo with no UTC offset is rejected before mutation.
- The same shared scalar validation now protects trade-risk configuration, account-equity binding, portfolio-risk configuration and plan risk, and quote-freshness thresholds. Existing supported numeric-text/Decimal/Fraction/NumPy real adapters remain.
- Oversized persisted daily equity anchors fail closed through the existing invalid-state path rather than escaping as OverflowError. Corrupt files are not overwritten, re-anchored or automatically adopted.
- Finite cooldowns larger than timedelta can represent now return a cooldown block after a qualifying loss streak rather than crashing. Normal microsecond/expiry behavior and no-streak admission are preserved.
- 40 new regression/control methods; 2,870 tests pass on source, clean stage and exact final ZIP extraction. Retained tests are unchanged except three build-version expectations.
- All 857 frozen scenario comparisons are identical to v2.5.78: 856 successful results and one required, unchanged simulation-range refusal. A separate 294-case scalar matrix matches the intended domain throughout.
- No enhancement, strategy tuning, dependency addition, live execution or state migration. Read the deep audit and validation reports. Back up runtime evidence and extract fresh. Real broker replay and native Windows/MT5 shadow acceptance remain open gates.
