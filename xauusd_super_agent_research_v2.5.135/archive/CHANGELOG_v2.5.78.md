# v2.5.78 — simulation arithmetic and retained evidence

- Fixed-fraction simulation transitions now preserve normalized float operands until the final balance conversion, avoiding recoverable intermediate underflow/overflow and repeated rounding. Truly unrepresentable final balances still fail; binary64 per-step rounding, debt absorption, IID draw policy and terminal risk semantics remain.
- Empirical percentiles use exact ranks and convex interpolation with a single final conversion. Identical tiny/huge populations no longer lose their constant value or generate unordered percentile packets. Invalid percentile domains/empty populations fail explicitly.
- Declared v1 simulation summaries are checked against retained terminal outcomes when the complete population is available, including paths already absorbed before the display horizon. Positive prefixes and selected subsets are not misrepresented as a full terminal population.
- The displayed-sample median uses a safe add/halve order, preserving subnormals without overflowing huge pairs. Chart labels, formatting and missing-point rules are unchanged.
- 43 new regression/control methods; 2,830 tests pass on source, clean stage and exact final ZIP extraction. Prior tests are unchanged except three build identities.
- All 707 prior replay cases remain identical. An additional 150 simulation pairs are independently reviewed: 149 corrected results match exact-operand oracles; one true final-overflow case is correctly refused. This is 857 scenario pairs, not 857 successful executions.
- No feature, dependency, strategy optimization, live execution, schema migration or historical evidence rewrite. Back up evidence and extract fresh; regenerate affected simulations deliberately from preserved settings.

Read DEEP_AUDIT_REPORT_v2.5.78.md and VALIDATION_REPORT_v2.5.78.txt. Real broker replay and native Windows/MT5 shadow acceptance remain open gates.
