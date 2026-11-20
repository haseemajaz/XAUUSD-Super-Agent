# v2.5.36 — Tick CSV and executable replay integrity

Maintenance only; no new strategy or automatic order execution.

- Tick CSV parsing now reads one byte snapshot with strict, case-insensitive unique headers and exact row widths. Empty data, malformed/crossed/nonpositive/nonfinite quotes fail at ingestion.
- CSV clocks must be exactly one explicit-offset ISO `time` column (up to nanosecond precision) or integer Unix-millisecond `time_msc` column. Naive/numeric `time`, fractional/scientific `time_msc` and dual-clock files are refused rather than guessed. Explicit offsets normalize to UTC.
- Stable ordering preserves the source order of equal-time quotes; reordering is disclosed with source filename and exact-byte SHA-256 provenance.
- Direct tick validation rejects non-DataFrames, duplicate columns, NaT and boolean/complex/temporal/container quote coercion. Equal-time quotes remain legal.
- Stop/target must be finite positive real values and slippage finite nonnegative/nonboolean. Validation applies even when there is no entry tick. Executable entry/exit and outcome arithmetic must remain positive/finite where appropriate.
- A declared exit horizon beyond the archive no longer turns an unresolved trade into a completed TIME exit. It is CENSORED/DATA_END with no realized P&L. A stop or target observed before data exhaustion remains resolved.
- Entry, exit, price P&L and R/excursion fields retain calculation precision instead of fixed eight-/six-decimal rounding.
- CLI results use strict JSON and atomic replacement. A failed publication preserves the previous result and removes its temporary file. Relative output paths retain CWD semantics.

## Compatibility and limits

CSV exporters with two clocks must deliberately select and reconcile a clock before import; the loader does not guess which one is authoritative. Naive clocks require verified source-zone reconciliation outside this tool, not blindly appending Z. Downstream display formatting can round, but should not feed display values back into accounting.

For a covered time horizon without an exact quote, existing TIME valuation still uses the latest observed quote at/before the cutoff. This is a replay mark, not evidence of an executable fill at the requested instant. Data-gap coverage, equal-time source order, source authentication, broker commissions/swaps and actual slippage remain external evidence requirements. A checksum is not a signature or proof of market completeness.

Database schemas remain web/paper/tracker 4/3/3; snapshot schema remains 1. Preserve full coordinated data/audit/risk/ownership state; stop launchers and back up before replacing code. Live shared-MT5 SDK backtesting remains disabled. Windows/Tk/MT5 broker validation, full operational soak and forced-kill/WAL recovery remain enhancement gates.
