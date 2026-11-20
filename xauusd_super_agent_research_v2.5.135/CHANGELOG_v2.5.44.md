# Changelog — v2.5.44

Maintenance-only ownership verification and database compatibility pass.

- Web research binding now publishes process-local verification only after validation, commit and owned connection cleanup succeed.
- Allocation, preflight, transaction, commit or close errors leave verification revoked, even when a late error follows a persisted owner insert. A fresh explicit same-owner bind can validate and reuse the persisted generation; no automatic reassignment occurs.
- Binding refuses zero, older and newer schema versions instead of assigning/reverifying ownership in an unsupported database. Initialize/migrate a supported older database deliberately before binding.
- Supported core tables, known incompatible paper-table signatures and export identity/counters are checked before the writer reservation and again after BEGIN IMMEDIATE.
- Guarded web reads/writes use the same compatibility check. Missing export tables and known hybrid schemas are controlled ResearchProfileError refusals, not accepted metadata or generic missing-table errors.
- Added 25 real-SQLite regression methods. Adapted one inherited cleanup mock to bypass the new preflight so it still tests its intended ownership-error/cleanup failure; primary-error and close-attempt assertions remain unchanged.

Schemas remain web/paper/tracker 4/3/3 and OHLC manifest 1. No strategy, dependency or automatic execution was added. Atomic backup/hard-link requirements from v2.5.42 remain. Shared live-MT5 SDK backtesting stays disabled.

Stop all launchers and preserve coordinated databases/profiles/audit/outbox/risk state before replacing code. Failed commit/close is not proof of rollback: inspect durable metadata before explicit retry. Compatibility checks are known-schema guards, not source authentication or coordinated restore certification. Intended Windows/Python 3.12/Tk/MT5, concurrent operation and forced-shutdown/demo-shadow gates remain outstanding.
