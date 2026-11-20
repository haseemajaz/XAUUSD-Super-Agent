# v2.5.71 — remaining span-EMA consumers and confluence volume safety

- Replaced all 32 remaining direct span-based EWM sites: 31 positive-price EMA calculations across seven legacy modules, plus one signed MACD signal calculation.
- Price consumers reuse the existing first-seeded delta EMA. Added a separate signed helper supporting negative/zero oscillators and finite opposite-sign endpoints whose subtraction would overflow. No positive-price contract was relaxed.
- Fixed EMA span=1 to return an owned identity series. Huge-to-small positive jumps previously cancelled to zero and raised an error.
- Triple Confluence now computes finite consumed volume means and Decimal ratios/display percentages. Zero-baseline expansion is undefined: return no setup until a positive baseline is available, rather than dividing by zero or inventing a percentage.
- Extreme finite ratios no longer crash percentage formatting; very large finite volumes no longer overflow their intermediate sum and silently suppress valid expansion.
- Existing strict >5% expansion and >30% strong-volume thresholds remain, with explicit boundary tests. Ordinary signal names and percentages are retained; boundary roundoff can differ from old multiplied floats.
- 43 new regression/control methods; 2,514 total retained/new executed tests. Only three prior test files update expected build identity; every other prior test file is byte-identical. No tests/assertions removed, skipped or weakened.
- No tracker schema/history changes, new execution capability, dependency, feature or strategy optimization.

See DEEP_AUDIT_REPORT_v2.5.71.md and VALIDATION_REPORT_v2.5.71.txt. Back up state/audit files and use a fresh extraction. Actual broker-data replay and native Windows/MT5 shadow operation remain required before enhancements.
