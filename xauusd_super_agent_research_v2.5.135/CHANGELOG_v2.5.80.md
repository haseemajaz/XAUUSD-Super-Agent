# v2.5.80 — calendar scalar validation and native broker fidelity

- News before/after windows and source-age thresholds reject lossy complex/array inputs using the existing finite scalar validator. Supported numeric adapters, duration rounding, filtering and coverage policies remain.
- Native broker integer constraints are validated against original operands and preserved as exact integers, rather than being rounded through binary64 first. Fractional rational constraints cannot masquerade as integral values after conversion.
- Negative native broker values are rejected before conversion can underflow them into accepted negative zero. Float-field normalization and native-only broker contracts remain.
- Oversized broker numbers and private lot-rounding inputs now give ValueError. Oversized native plan prices/equity/spread return an unapproved plan before anchor mutation rather than leaking OverflowError.
- 40 new regression/control methods; 2,910 total tests pass on source, clean stage and exact final ZIP extraction. Retained test files are unchanged except three build-version expectations.
- All 857 prior scenario comparisons are identical (856 successful outputs, one expected range refusal). A further 832 calendar/filter comparisons are identical and match inclusion expectations. Independent domain/oracle checks cover 1,752 broker constraint cases and 63 calendar scalar cases.
- No enhancement, dependency addition, strategy tuning, live-order capability or historical-state migration. Read the deep audit/validation reports, back up runtime data and extract fresh. Real broker replay and native Windows/MT5 shadow validation remain open gates.
