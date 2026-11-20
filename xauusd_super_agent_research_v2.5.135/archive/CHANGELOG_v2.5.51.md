# Changelog — v2.5.51

Maintenance-only native outcome evidence and finite aggregation.

- Paper summary validates every WIN/LOSS row as native finite numeric P&L with sign matching status. NULL resolved P&L is an error, not silently omitted from the denominator. SQLite TEXT/BLOB coercion cannot become performance evidence.
- Summary totals/means use existing finite numerical helpers rather than SQLite SUM/AVG. Valid cancellation residuals survive; unrepresentable totals raise ValueError instead of returning Infinity or a coalesced zero.
- Drift monitoring rejects stored TEXT/BLOB P&L even when Python float() could parse it. Existing timestamp, sign, recent/baseline and full selected-history invalid-evidence quarantine policies remain.
- Portfolio checks require native finite stored risk percentages and P&L. This prevents Python/SQLite interpretation mismatches such as stored '0_5' hiding open exposure or '-1_0' understating a weekly loss.
- Open risk and weekly weighted P&L use finite sums. Small remaining losses are not cancelled away by SQL accumulation; mathematically finite cancellation avoids spurious overflow. Unrepresentable products/totals fail closed.
- Invalid ledger/aggregate evidence blocks approval and presents open-risk/weekly-P&L metrics as null, not apparently valid totals. Valid metrics and policy thresholds are unchanged.
- Added 36 regression methods. No inherited behavioral assertions were relaxed; only current-version expectations advanced.

Schemas unchanged: web/paper/tracker 4/3/3; OHLC manifest 1. No strategy, risk threshold, dependency or order-execution addition. Existing positive EXPIRED-profit exclusion, negative censored risk accounting and gross price-R basis remain.

Compatibility: summary now raises ValueError on invalid resolved evidence; drift returns an invalid-evidence quarantine decision; risk returns a blocked decision with unknown metrics. Consumers must not replace these errors/nulls with healthy zeroes. SQLite REAL-affinity values already stored as native numbers remain valid. Separate CSV/text ingestion contracts are unchanged. No historical rows are repaired or rewritten. Preserve runtime data and stop all launchers before upgrading. Windows/Tk/MT5, sustained contention, forced-kill/WAL/coordinated restore and intended-broker demo-shadow testing remain enhancement gates.
