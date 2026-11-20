# v2.5.40 — Conservative generic sizing and stale estimate rejection

Maintenance only; no strategy, application dependency or automatic execution added.

- The generic position-size endpoint uses a pure Decimal-based helper with finite positive scalar settings and explicit nonzero stop distance. Duplicate known query controls and invalid/unreportable arithmetic return controlled HTTP 400 with zero lot/actual risk, not HTTP-success error packets.
- Volume is floored to the configured decimal step after risk-budget and maximum caps, without the old positive epsilon. The actual serialized float lot must satisfy minimum/maximum, step-grid and risk-budget checks. No minimum lot is forced through a too-small budget.
- Lots, stop distance/pips and budget/actual risk retain calculation precision instead of fixed eight/five/one/two-decimal rounding. Sub-cent risk and sub-eight-decimal volumes no longer become misleading zeroes while approved.
- High finite balances avoid premature balance*percentage overflow; underflow/unreportable results fail closed. Unexpected helper faults return finite HTTP 500 failure packets.
- The existing risk_usd field remains a legacy alias; risk_budget and risk_units clarify caller-balance units. Pip value must use the same currency units as balance; no currency conversion is performed. This is generic advice, not native broker qualification, margin approval or execution authorization.
- Optional dashboard sizing clears old estimates on invalid inputs, selection clearing, stale feed, errors or malformed responses. Zero/bad risk inputs no longer silently default to 1 percent.
- Pending results are bound to a request nonce, selection, inputs, balance, account identity, symbol, currency and current feed freshness. Old responses/failures cannot overwrite newer estimates. Current unsupported responses clear rather than leave stale lots visible.
- UI displays actual modeled risk as an estimate in known account currency (otherwise account units), without assuming USD or hiding sub-cent risk through cent rounding. Absent optional sizing widgets remain harmless.

## Compatibility and limits

Keep downstream display formatting separate from accounting. Error statuses are now 400/500; valid but below-minimum estimates still return 200 with approved=false and zero lots/actual risk. risk_usd naming is retained for old clients, not proof of USD conversion. Settings are normalized to finite binary64 then their round-trip decimal text; this is not arbitrary-precision input or a complete native broker model. Unrepresentable grid/risk outputs may be refused conservatively.

The optional widget is not present in the current compact dashboard layout; its actual functions are covered by Node VM tests, not a full visual browser certification. Generic estimates still omit broker margin, commissions, swaps, spread/slippage and verified contract/currency conversion. Never treat approved=true here as the broker-aware risk gate or permission to trade.

Schemas remain web/paper/tracker 4/3/3 and OHLC manifest 1. Back up/preserve coordinated history/audit/risk/ownership state before upgrade. Windows/MT5 shadow/soak/forced-kill/WAL validation remains required. Shared live-MT5 SDK backtesting stays disabled.
