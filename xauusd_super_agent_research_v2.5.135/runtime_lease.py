"""Nonblocking process lease for launchers sharing one live output directory.

OS locks release on process exit/crash. The lock file is intentionally retained;
unlinking a held lock could allow another writer to acquire a different inode.
Embedded callers must acquire their own lease before starting live loops.
"""
from __future__ import annotations

import errno
import os
from pathlib import Path
import threading
import weakref
from app_paths import _note_cleanup_failure


_leases = weakref.WeakSet()


def _detach_inherited_leases():
    primary = None
    for lease in list(_leases):
        try:
            lease._detach_after_fork()
        except BaseException as error:
            if primary is None:
                primary = error
            else:
                _note_cleanup_failure(primary, error, context='Inherited lease detach')
    if primary is not None:
        raise primary


if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_detach_inherited_leases)


class RuntimeLease:
    def __init__(self, path):
        self.path = Path(path).resolve()
        self._handle = None
        self._owner_pid = None
        self._guard = threading.RLock()
        self._locked = False
        self._cleanup_pending = False
        _leases.add(self)

    def _detach_after_fork(self):
        # Never LOCK_UN: inherited flock descriptors share the parent lock.
        # A failed child close remains quarantined, with no explicit unlock on
        # a subsequent child retry either.
        self._guard = threading.RLock()
        self._locked = False
        self._owner_pid = os.getpid() if self._handle is not None else None
        self._close_locked()

    def acquire(self):
        if self._owner_pid not in (None, os.getpid()):
            self._detach_after_fork()
        with self._guard:
            return self._acquire_locked()

    def _acquire_locked(self):
        if self._cleanup_pending:
            raise RuntimeError('Runtime lease cleanup is pending; retry close before reuse')
        if self._handle is not None:
            return self
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = self.path.open('a+b')
        # Retain even an unsuccessfully acquired handle until close is known.
        self._handle = handle
        self._owner_pid = os.getpid()
        self._locked = False
        self._cleanup_pending = True
        try:
            if os.name == 'nt':
                import msvcrt
                handle.seek(0, os.SEEK_END)
                if handle.tell() == 0:
                    handle.write(b'\0');handle.flush()
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BaseException as error:
            primary = error
            if isinstance(error, OSError) and (
                error.errno in {errno.EACCES, errno.EAGAIN}
                or getattr(error, 'winerror', None) in {32, 33}
            ):
                primary = RuntimeError(
                    'Another live scanner owns this data directory. Stop START.bat '
                    'or START_SCANNER.bat before starting the other. Do not delete '
                    'the lock or state files to bypass it.'
                )
            try:
                self._close_locked()
            except BaseException as secondary:
                _note_cleanup_failure(primary, secondary, context='Failed lease acquisition cleanup')
            if primary is not error:
                raise primary from error
            raise
        self._locked = True
        self._cleanup_pending = False
        return self

    def close(self):
        if self._owner_pid not in (None, os.getpid()):
            self._detach_after_fork()
            return
        with self._guard:
            self._close_locked()

    def _close_locked(self):
        handle = self._handle
        if handle is None:
            return
        self._cleanup_pending = True
        primary = None
        try:
            already_closed = handle.closed is True
        except BaseException as error:
            primary = error
            already_closed = False
        if not already_closed:
            if self._locked:
                try:
                    if os.name == 'nt':
                        import msvcrt
                        handle.seek(0)
                        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
                    self._locked = False
                except BaseException as error:
                    if primary is None:
                        primary = error
                    else:
                        _note_cleanup_failure(primary, error, context='Lease unlock')
            try:
                handle.close()
            except BaseException as error:
                if primary is None:
                    primary = error
                else:
                    _note_cleanup_failure(primary, error, context='Lease handle close')
        try:
            closed = handle.closed is True
        except BaseException as error:
            closed = False
            if primary is None:
                primary = error
            else:
                _note_cleanup_failure(primary, error, context='Lease close inspection')
        if closed:
            self._handle = None
            self._owner_pid = None
            self._locked = False
            self._cleanup_pending = False
        elif primary is None:
            primary = RuntimeError('Runtime lease handle remains open; retry close before reuse')
        if primary is not None:
            raise primary

    def __enter__(self):
        return self.acquire()

    def __exit__(self, exc_type, exc, tb):
        try:
            self.close()
        except BaseException as secondary:
            if exc is None:
                raise
            _note_cleanup_failure(exc, secondary, context='Runtime lease context release')
        return False
