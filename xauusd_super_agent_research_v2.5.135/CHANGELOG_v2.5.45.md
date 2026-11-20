# Changelog — v2.5.45

Maintenance-only persistent paper-ledger transaction recovery.

- Uncertain transaction outcomes now quarantine the ledger instance before best-effort native close. Managed reads/writes, portfolio evaluation and drift evaluation refuse further use until explicit restart/reopen and persisted-state inspection.
- Failed or interrupted rollback no longer hides the original transaction error. Secondary rollback, transaction-state and close failures are attached as diagnostic notes.
- Rollback must leave no active transaction. Commit errors are treated as uncertain even when rollback succeeds: an error may follow persistence. Commit returning with an active transaction is also refused.
- BEGIN is inside the recovery boundary; a late BEGIN failure cannot leave its reservation silently open when rollback succeeds.
- Event writes now use owned BEGIN IMMEDIATE transactions rather than a raw SQLite context manager that could commit preexisting pending work.
- Close remains available for cleanup retry after quarantine, but successful retry does not rehabilitate the old instance. Normal closed instances also refuse further public data access.
- Added 24 regression methods; existing primary-error, admission, accounting, ownership and concurrency assertions were not weakened.

Schemas stay web/paper/tracker 4/3/3 and OHLC manifest 1. No strategy, dependency or order execution added. Existing Flask dependencies were restored in the test environment only; release requirements are unchanged. Shared live-MT5 SDK backtesting stays disabled.

Operational change: broker reconnect is not ledger recovery. Stop/restart/reopen deliberately and inspect signals, trades, outbox and coordinated state after an uncertain outcome. A late commit error can mean data was persisted; do not blindly repeat it. Atomic backup hard-link requirements still apply. Stop all launchers and preserve complete runtime state before replacing code. Native Windows/MT5, forced-shutdown/WAL/coordinated restore and sustained concurrency gates remain.
