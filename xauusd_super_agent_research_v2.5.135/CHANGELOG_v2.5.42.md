# Changelog — v2.5.42

Maintenance only; no strategy additions or order execution.

- SQLite recovery copies are staged in hidden unique files, converted to standalone DELETE-journal databases, quick-checked, closed and file-fsynced before atomic no-overwrite publication.
- Failed/interrupted copies no longer appear under completed backup filenames. Normal failures clean their own staging artifacts; abrupt termination can leave hidden orphans.
- Automatic web, web migration and legacy-adoption copies use timestamp-plus-UUID names. Existing destinations, including dangling symlinks, are never overwritten.
- Web migration and standalone backup now hold SQLite writer reservations while a separate connection captures committed data. Clear-data backup retains its existing writer reservation.
- Retention explicitly protects the new recovery copy even when older files have future modification times. Directories/symlinks are skipped; old-file inspection/deletion errors warn rather than invalidate the new copy.
- Added 23 regression methods. Updated one existing migration fault-injection fixture to provide a separate backup reader while retaining its forced-DDL-failure/rollback assertions.

## Upgrade and compatibility

**A trusted local, same-filesystem directory supporting hard links is required.** Unsupported publication fails closed; there is no overwrite/non-atomic fallback. Stop all launchers before replacing code and preserve coordinated databases, profiles, audit/outbox/risk state. Never automatically promote a hidden staging file to a recovery copy.

Schemas remain web/paper/tracker 4/3/3 and OHLC manifest 1. No dependency was added. Shared live-MT5 SDK backtesting remains disabled. Windows sharing retry is bounded; native Windows/Tk/MT5, real filesystem/power-loss recovery and broker demo shadow validation are still required before enhancements.
