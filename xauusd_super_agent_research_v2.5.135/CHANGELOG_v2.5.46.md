# Changelog — v2.5.46

Maintenance-only fatal runtime handling and confirmed paper-checker reporting.

- Persistent ledger exposes a read-only, locked unavailable_reason without querying SQLite or restoring permission.
- Scanner recognizes ledger quarantine even when the original failure is an OSError/commit error rather than LedgerUnavailableError. Fatal failures stop the loop immediately, signal cancellation and propagate the original error instead of entering five-second retry cycles.
- Dashboard/health/status/console reporting failures cannot replace the primary exception inside the loop error handler. Failed diagnostics halt rather than continuing with an untrustworthy status/view; secondary failures are diagnostic notes.
- start() retains its existing handler restoration/resource-disposal finally path. Ordinary cleanup errors remain retryable; a specific fatal stop reason is no longer replaced with generic 'Scanner stopped' during dashboard cleanup.
- Trade checker returns ERROR events for confirmed invalid-side/geometry/risk closures. False/rejected close calls report no success event; exceptions still propagate. Already-closed rows are not reported twice.
- Added 25 runtime/checker regression methods; current-build assertions advanced without weakening inherited behavioral tests.

Schemas remain web/paper/tracker 4/3/3 and OHLC manifest 1. No strategy, dependency or order execution added. Existing Flask dependencies were restored in the isolated test environment only. Shared live-MT5 SDK backtesting remains disabled.

Operational change: an unrecoverable ledger or failed diagnostics now terminates the paper scanner rather than idling in retries. Stop/restart/reopen deliberately and inspect durable trades/signals/outbox before retrying; a late commit may already have persisted. Native cleanup and GUI rendering are still best effort. Existing hard-link backup requirements apply. Preserve coordinated runtime data and stop all launchers before replacing code. Native Windows/Tk/MT5, sustained concurrency and forced-shutdown/coordinated recovery remain enhancement gates.
