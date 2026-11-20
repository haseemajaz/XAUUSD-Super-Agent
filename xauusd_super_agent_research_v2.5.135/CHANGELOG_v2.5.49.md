# Changelog — v2.5.49

Maintenance-only final gross outcome consistency.

- WIN/LOSS/EXPIRED closures validate stored BUY/SELL side and native, finite, positive executable entry/stop/target with directional geometry. Corrupt SQLite TEXT is not coerced into normal evidence.
- Supplied pnl_r must match the gross directional price mark divided by stored initial stop distance. Mislabeled, inflated or understated outcomes and nonfinite computed R are rejected before persistence.
- Normal closure validates opening time and refuses an observation preceding opening. Without a quote timestamp, processing time is the mark-time fallback. Legacy naive opening timestamps still explicitly mean UTC; offset-aware timestamps normalize to UTC.
- Checker and ledger share stored geometry/opening validation, so corrupt text/nonpositive levels become confirmed ERROR outcomes rather than misleading normal results. Timestamp normalization overflow is handled as a data error.
- Legitimate partial/manual exits, positive/negative/zero censored EXPIRED marks, sub-cent precision and tight floating-point tolerance remain supported. No stop/target-hit requirement was added.
- ERROR closure retains its existing explicit zero-P&L evidence policy. Existing quote fences, transactional outbox, rollback and uncertain-commit quarantine remain.
- Added 32 regression methods; all inherited behavioral assertions remain unchanged apart from current-version expectations.

Schemas remain web/paper/tracker 4/3/3 and OHLC manifest 1. No strategy, signal threshold, dependency or order-execution addition.

Compatibility: pnl_r is gross price-based R, not commissions/swaps/fees-adjusted net P&L. External direct-close adapters must supply this basis. This is arithmetic/data integrity, not proof of fill authenticity, exit trigger, forward-horizon timing or strategy profitability. Existing historical closures are not automatically repaired. Raw ERROR rows can retain invalid values and are not ordinary performance evidence. Preserve coordinated runtime data and stop all launchers before replacing code. Native Windows/Tk/MT5, sustained concurrency, forced-kill/WAL recovery and broker demo-shadow validation remain enhancement gates.
