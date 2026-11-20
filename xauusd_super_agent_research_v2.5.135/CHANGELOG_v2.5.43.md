# Changelog — v2.5.43

Maintenance-only SQLite failure-attribution pass; no strategy expansion.

- Database setup, ownership guards, binding, initialization, read/write scopes and backup source/destination cleanup now preserve an existing operation exception instead of replacing it with rollback/close errors.
- Requested rollback and close are each attempted even if the earlier cleanup fails or is interrupted. Secondary failures are attached as exception notes on supported Python runtimes.
- Paper-ledger constructor cleanup follows the same rule, including secondary KeyboardInterrupt/SystemExit failures.
- Cleanup-only errors still propagate after all cleanup attempts. A close failure after commit is not silently treated as success; callers must inspect persisted state before retrying.
- Added 24 regression methods. Strengthened the existing read-guard regression to expect the original ownership error rather than its secondary rollback error; retained its close-attempt assertion.

No schema bump: web/paper/tracker 4/3/3; OHLC manifest 1. No new dependency or automatic order execution. Atomic backup publication and hard-link filesystem requirements from v2.5.42 remain in effect. Shared live-MT5 SDK backtesting remains disabled.

Stop all launchers and preserve coordinated runtime databases/profiles/audit/outbox/risk state before replacement. This is diagnostic integrity and cleanup-attempt correctness, not a guarantee that native rollback/close succeeds or that a failed commit was not persisted. Intended Windows/Python 3.12/Tk/MT5, sustained concurrency and coordinated recovery/shadow validation remain required before enhancements.
