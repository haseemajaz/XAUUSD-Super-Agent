# v2.5.30 — Broker sizing boundary maintenance

- Add shared broker-spec validation before numeric coercion; reject boolean/text/missing/non-finite/negative values and fractional integer constraints.
- Return unavailable native sizing data for malformed specification objects rather than truncating constraints or fabricating defaults; include resolved symbol and reject supplied scope mismatches.
- Restrict gold alias fallback to the recognized gold family. Non-gold/unknown custom symbols resolve exactly, never silently as XAUUSD.
- Recompute exact structural R:R from levels; ignore rounded or supplied R:R for minimum qualification.
- Apply lot caps before Decimal step flooring, remove absolute epsilon promotion and retain internal lot/risk/risk-percentage precision.
- Preserve small open-risk/weekly-P&L values in portfolio decisions; reject NumPy boolean risk inputs/configuration.
- Guard malformed raw risk inputs and non-finite/underflow derived values; approved plans are rechecked against the original estimated risk budget.
- Restore daily anchor state after interrupted writes as well as ordinary failures.
- Add 42 regressions, including real SQLite paper-risk persistence and portfolio exposure/loss precision.
- Advance build to 2.5.30; schemas stay 4/3/3. No strategy, dependency or automatic execution added; live MT5 backtest restriction remains.
