# v2.5.41 — Atomic paper-ledger initialization and SQLite cleanup

Maintenance only. No strategy, dependency or automatic execution added; schemas unchanged.

- Paper schema DDL, column migration and user_version now commit in one explicit BEGIN IMMEDIATE transaction. Individual complete statements replace executescript's implicit commit. Ordinary failures or interruption roll back partial tables/indexes/columns/data/version.
- Concurrent readers cannot see the half-migrated catalog. Metadata is rechecked after obtaining the writer reservation, not trusted solely from a pre-lock read.
- Pre-migration backup uses a separate reader while the main connection reserves writers; other SQLite writers cannot cross the backup/migration boundary. Successful backups pass quick_check and retain their original schema/version/history.
- Backup names include a unique UUID so same-clock failed retries retain distinct recovery copies. A detected existing target is refused; ordinary failed backup attempts remove their own partial copy/sidecars after handles close. Successful backups remain retained even if later migration fails.
- Recognized web research tables are rejected before initial paper schema/journal mutation. Do not open scanner.db through TradeLedger or rename/delete foreign tables to force acceptance.
- WAL/FULL synchronization/foreign-key settings remain configured outside the DDL transaction. Newer schemas still fail before initial schema/journal mutation; fresh ledgers still avoid redundant migration backups.
- Failed web connection setup closes the allocated handle. Read cleanup attempts close even when rollback fails. Paper constructor rollback/close cleanup preserves the original initialization failure when ordinary cleanup errors are logged.

## Compatibility and operating limits

No schema version bump: web/paper/tracker remain 4/3/3 and OHLC manifest 1. Backup filename globs retain the pre_migration prefix but now include UUID suffixes. Existing valid ledgers and ownership/history rows are preserved. Known mixed/web databases now fail explicitly; use the correct isolated path and verified recovery copy, not manual schema deletion.

Rollback protects transactional DDL/data/version, not byte-identical files or connection/journal PRAGMA changes. Backup copies are not atomically published/power-loss-certified by this pass; forced termination can leave incomplete files requiring explicit integrity/recovery review. Trusted directories, path identity and manual recovery remain operator responsibilities. A quick_check success is not proof of broker authenticity, all foreign-key semantics or coordinated cross-file recovery.

Stop all launchers and preserve/back up the complete SQLite/audit/tracker/risk/ownership set before replacing code. Windows/MT5 shadow/soak, forced-kill/WAL and coordinated restore validation remain enhancement gates. Shared live-MT5 SDK backtesting remains disabled.
