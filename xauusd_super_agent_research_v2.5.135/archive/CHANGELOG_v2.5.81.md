# v2.5.81 — exact portfolio risk arithmetic

- Preserve native stored operands through weekly P&L multiplication and summation; recoverable product overflow/underflow no longer hides finite totals or residuals.
- Compare open exposure plus proposed risk, and weekly losses, against normalized limits before rounding diagnostics. Existing open-cap equality (allowed) and weekly-loss equality (blocked) remain inclusive as documented.
- Nonzero final aggregates that round to zero, and truly unrepresentable final totals, fail closed with unknown financial metrics instead of presenting fabricated flat performance.
- Rounded JSON diagnostics remain floats. Near a numerical boundary they are not the decision operands; native binary64 semantics apply, not a new decimal-currency interpretation or epsilon allowance. Some decisions and final-bit diagnostics intentionally change.
- 40 new regression/control methods; 2,950 tests pass on source, clean stage and exact final ZIP extraction. All prior tests unchanged except three build-version expectations.
- All 1,689 prior frozen comparisons remain identical (1,688 successful outputs plus one expected simulation refusal). A further 352 temporary-ledger cases match an independent Decimal oracle exactly; 26 admission decisions change, with all ledger dumps unchanged. Of 256 ordinary seeded cases, no admission changes and 18 corrected diagnostic values.
- No enhancement, dependency, strategy tuning, risk-limit setting change, live execution or history migration. Read the deep audit/validation reports. Back up runtime data and extract fresh; real broker replay and native Windows/MT5 shadow acceptance remain open gates.
