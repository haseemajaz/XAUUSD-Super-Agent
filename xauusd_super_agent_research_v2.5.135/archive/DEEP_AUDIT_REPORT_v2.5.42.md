# Deep audit — v2.5.42

## Scope and confirmed findings

Reviewed SQLite backup publication, migration/adoption captures, standalone backup, clear-data recovery and automatic retention. All experiments used synthetic data in temporary directories; no broker account or production history was modified.

Previously copies were written directly to final recovery names. An injected partial copy and abrupt process exit left a final-named, incomplete database. Timestamp-only automatic and web migration/adoption names could overwrite evidence under frozen clocks/retries. Retention sorted only modification times: an older future-dated file could outrank and delete the newly captured pre-clear recovery copy. Directories/symlinks and failures deleting unrelated old files could abort a successful backup. Web migration capture was outside the migration writer reservation; standalone backup used only a Python lock rather than SQLite writer exclusion.

## Changes and boundaries

The shared helper writes to a uniquely owned hidden file in the destination directory. It uses SQLite backup, requires a standalone DELETE journal, checks quick_check, closes the copy, and fsyncs its file. An atomic hard link publishes the complete copy without overwriting an existing destination. No fallback to overwrite or non-atomic copy exists. Existing/dangling destinations are refused. WinError 5/32/33 publication failures receive bounded retries; other errors and collisions are raised. POSIX directory fsync is best effort, not a power-loss guarantee.

Paper migration already holds its writer reservation; web migration/adoption, clear and standalone capture now likewise use a separate transaction-free source reader while the owning write connection holds BEGIN IMMEDIATE. Backing up an active transactional source is refused to avoid hangs. Fresh empty web initialization does not create a redundant migration backup. Migration, adoption and automatic filenames include UUIDs. Reservations constrain SQLite writers, not external filesystem mutation.

Normal failure cleanup only removes this attempt's hidden stage and sidecars. Process exit can leave hidden orphans; they are not finished recovery files, counted by retention, promoted or restored automatically. Published copies remain available if a later schema or clear operation fails. Retention skips symlinks/directories, protects the current copy regardless of timestamps, and warns on old-file errors. Permission failures can leave more files than the configured retention cap. This does not redesign manual backup policy or authenticate files.

## Regression evidence

23 new methods cover standalone WAL copies, active-source rejection, existing/dangling/racing destinations, partial copy, integrity/fsync/publication failures, no fallback, closed-stage publication, bounded Windows-error retry, frozen clocks, future-mtime retention, symlink/directory/permission handling, clear failure preservation, hidden orphans, migration and standalone writer exclusion, and process exit during/after capture. Against v2.5.41: 5 assertion failures, 2 errors, 15 skips and 1 passing method. Skips cover helper-specific tests unavailable in that baseline; these are test outcomes, not seven independent bugs.

All 1,268 current source tests passed. An inherited migration fault-injection fixture was adapted to return a distinct backup source connection and now asserts the intended forced migration exception; its version/column/table rollback checks are unchanged. Syntax, clean staging, archive content checks and extracted archive regression evidence are recorded separately.

## Remaining pre-enhancement gates

- Hard-link-capable local/same-filesystem storage is required. Unsupported/network/special filesystems must fail closed and be evaluated on the intended machine. Bounded simulated Windows errors are not native Windows certification.
- quick_check establishes structural SQLite integrity, not provenance, foreign-key completeness, cross-file lineage/audit/outbox/risk consistency or profitability. Coordinated restore remains manual and must be validated.
- Abrupt os._exit fault-stage tests do not certify hardware power loss, storage caches, every crash boundary, disk exhaustion or sustained contention. Large-database performance, lock-duration and forced-kill/WAL recovery still need operational testing.
- Trusted directories and runtime leases remain necessary; symlink/file replacement by outside actors and cross-process filesystem cleanup races are not certified.
- Native Windows/Python/Tk/MT5 startup, stale/reconnect/rollover/DST behavior, concurrent scanner/checker/server soak and intended broker demo fills remain required before strategy expansion.

Schemas stay web/paper/tracker 4/3/3 and OHLC manifest 1. No automatic order execution, strategy expansion, dependency, production certification or claim that every possible bug is removed is made. Stop all launchers and preserve complete coordinated runtime state before upgrade. Shared live-MT5 SDK backtesting remains disabled.
