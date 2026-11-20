"""Validated offline SQLite copies, atomically linked without overwriting backups.

Requires local/same-filesystem hard-link support. This is not a coordinated
restore tool, source authentication or hardware power-loss certification.
"""
from sqlite_resources import managed_sqlite_connection
import os
from pathlib import Path
import sqlite3
import tempfile
import time
from operational_log import warn_rate_limited
from app_paths import _note_cleanup_failure


def _cleanup_backup_artifacts(stage, *, primary=None):
    """Try every suffix; diagnostics cannot mask an active operation failure.

    Ordinary cleanup OSErrors remain best-effort after publication. With no
    primary, interrupts are deferred until all suffixes have been attempted.
    """
    deferred = None
    for suffix in ('', '-wal', '-shm', '-journal'):
        artifact = Path(str(stage) + suffix)
        try:
            artifact.unlink(missing_ok=True)
        except BaseException as error:
            preserved = primary if primary is not None else deferred
            if preserved is not None:
                _note_cleanup_failure(preserved, error, context='Backup temp cleanup')
            elif not isinstance(error, OSError):
                deferred = error
            if isinstance(error, OSError):
                try:
                    warn_rate_limited('sqlite-backup-temp-cleanup',
                        'Backup temp cleanup failed; inspect hidden orphan files: ' + str(error))
                except BaseException as diagnostic:
                    preserved = primary if primary is not None else deferred
                    if preserved is not None:
                        _note_cleanup_failure(preserved, diagnostic, context='Backup cleanup warning')
                    elif not isinstance(diagnostic, Exception):
                        deferred = diagnostic
                    # Ordinary warning failures are best-effort, not failed
                    # publication. Do not swallow cancellation/exit requests.
    if primary is None and deferred is not None:
        raise deferred


def _link_no_overwrite(source, target):
    delays=(.05,.1,.2,.4,.8)
    for attempt in range(len(delays)+1):
        try:
            os.link(source,target)
            return
        except OSError as exc:
            if isinstance(exc,FileExistsError) or getattr(exc,'winerror',None) not in {5,32,33} or attempt==len(delays):
                raise
            time.sleep(delays[attempt])


def publish_sqlite_backup(source, target):
    """Caller owns source lifetime and, if needed, a separate writer reservation.

    No transaction may be active on the backup source connection: copying an
    active writer can hang. Final names appear only after validation/close/fsync.
    Unsupported publication filesystems fail closed; there is no overwrite or
    non-atomic fallback. Normal cleanup removes only this attempt's temp files.
    """
    if source.in_transaction:
        raise RuntimeError('Backup requires a separate source connection without an active transaction')
    target=Path(target)
    target.parent.mkdir(parents=True,exist_ok=True)
    target=target.parent.resolve()/target.name
    if os.path.lexists(target):
        raise FileExistsError('Backup destination already exists')
    stage=None
    primary=None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent,prefix='.'+target.name+'.',suffix='.sqlite.tmp',delete=False) as handle:
            stage=Path(handle.name)
        with managed_sqlite_connection(sqlite3.connect(stage)) as destination:
            source.backup(destination)
            # Make the copy standalone; never publish a main DB that depends on
            # a temporary WAL/shm file under another name.
            mode=destination.execute('PRAGMA journal_mode=DELETE').fetchone()[0]
            if str(mode).lower()!='delete':
                raise RuntimeError('Backup could not be converted to a standalone database')
            check=[row[0] for row in destination.execute('PRAGMA quick_check').fetchall()]
            if check!=['ok']:
                raise RuntimeError('Backup integrity check failed')
        with stage.open('rb+') as handle:
            os.fsync(handle.fileno())
        _link_no_overwrite(stage,target)
        if os.name!='nt':
            try:
                fd=os.open(target.parent,os.O_RDONLY)
                try:os.fsync(fd)
                finally:os.close(fd)
            except OSError:
                pass  # Directory durability is not universally supported.
        return target
    except BaseException as error:
        primary = error
        raise
    finally:
        if stage is not None:
            _cleanup_backup_artifacts(stage, primary=primary)
