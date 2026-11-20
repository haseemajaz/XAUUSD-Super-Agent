# Deep audit — v2.5.41

## Scope and confirmed defects

Traced paper-ledger schema initialization/migration/backup and web SQLite connection setup/read cleanup. Tests use real temporary SQLite databases, injected failures and independent reader/writer connections; no broker, real account history or production data was modified.

The old paper constructor wrapped executescript inside a connection context manager. executescript implicitly committed, while subsequent ALTER TABLE statements could also occur without an owned DDL transaction. A later schema, column, version or migration error could therefore leave newly committed objects or columns behind. A concurrent reader could see the updated catalog before migration/version completion. Complete individual SQLite statements now execute inside an explicit BEGIN IMMEDIATE reservation together with _migrate and the version stamp. Trigger bodies and quoted semicolons are parsed using sqlite3.complete_statement, not naive delimiter splitting.

The old backup occurred before the migration writer reservation. A second connection could mutate source rows across capture and migration. The new reservation freezes SQLite writers while a separate connection backs up the committed prior state, avoiding the hang caused by backing up a connection with an open write transaction. quick_check validates successful copies. Timestamp-only filenames could overwrite prior recovery evidence under identical clocks/retries; UUID suffixes retain distinct copies. Ordinary backup failures remove their own partial destination/sidecars after handles close; completed pre-migration copies are retained on later failure.

The paper constructor also accepted known older web research databases and added paper tables to them. A recognized foreign-table guard now refuses them before initial journal/schema changes, and metadata is checked again after the writer reservation. This is a known-schema guard, not exhaustive authentication/classification of arbitrary SQLite files.

Web _raw_conn leaked its allocated handle when a setup PRAGMA failed; read cleanup could skip close when rollback raised. Handles are now closed/close-attempted on those paths. Paper constructor explicitly attempts rollback and close on initialization failures. Ordinary cleanup exceptions there are logged while the initialization error is re-raised. Web rollback/close errors may still supersede earlier errors via Python exception context; this pass does not claim every exception-attribution problem is solved.

## Regression evidence

20 added methods cover full catalog rollback after schema/migration/version/commit/interruption errors, partial ALTER rollback, a fresh failed initialization, owned transaction state, trigger/quoted-semicolon parsing, incomplete SQL, known web/newer-schema refusal, concurrent writer exclusion during backup, failed-copy cleanup, frozen-clock retry copies, successful WAL/FULL/FK/version settings, concurrent-reader isolation and web setup/read cleanup failures.

On v2.5.40 the suite produced 18 assertion failures across subcases; these are regression outcomes, not independent defect counts. All 1,245 source tests passed. Existing valid backup/schema/ledger/admission/ownership tests remain intact; only current-build assertions were advanced to 2.5.41. Syntax, clean staging and freshly extracted ZIP results are recorded in VALIDATION_REPORT_v2.5.41.txt and release QA.

## Important limits and remaining gates

- Transactional rollback does not restore byte-identical DB files or journal-mode PRAGMA changes. Initial guards reject already-observed known foreign/newer schemas before those settings; filesystem replacement/symlink races are not certified.
- SQLite writer exclusion covers cooperating SQLite connections, not arbitrary file replacement or outside actors. Trusted directory ownership and the launcher's runtime lease remain necessary. Unrecognized custom or malformed schemas are not exhaustively classified by the new guard.
- Backup copies are written directly to unique destinations. Normal exception cleanup is tested; forced kill/power loss can leave partial artifacts. This pass does not provide atomic backup publication, full fsync durability certification or automatic restore. Verify recovered files and coordinated state deliberately.
- quick_check verifies structural SQLite integrity, not broker lineage, full foreign-key semantics, cross-file audit/outbox/risk consistency or profitability. Backup retention/cleanup and large-database/memory/disk-full behavior need operational testing.
- The schema source is trusted application code; the statement executor is not a general untrusted SQL sandbox. Future schema changes require transaction/visibility regressions, including any pragma or transaction-control additions.
- Native Windows/Python/Tk/MT5 startup/reconnect/stale quote/rollover/DST and broker demo-fill comparisons remain untested here. Sustained concurrent scanner/checker/server operation and forced-kill/WAL/backup/ownership restoration must pass before enhancements.

Schemas stay web/paper/tracker 4/3/3 and OHLC manifest 1. No history, ownership binding, audit chain or risk anchor is intentionally rewritten. Stop launchers and preserve/back up the complete coordinated state before code replacement. Shared live-MT5 SDK backtesting stays disabled. No strategy expansion, dependency, automatic execution, production certification or claim that all possible bugs are removed is made.
