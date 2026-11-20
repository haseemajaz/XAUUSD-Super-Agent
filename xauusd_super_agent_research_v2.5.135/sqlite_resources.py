"""Owned SQLite cleanup without losing the operation's original exception.

This does not guarantee rollback, connection disposal or commit outcome when
native cleanup fails. Cleanup-only failures remain errors, never silent success.
"""
from contextlib import contextmanager


def note_sqlite_failure(primary, action, error, *, context="SQLite cleanup"):
    """Best-effort diagnostics; formatting/notes never replace the primary."""
    try:
        detail=str(error)
    except BaseException:
        detail='<error text unavailable>'
    try:
        primary.add_note(f'{context} {action} failed ({type(error).__name__}): {detail}')
    except BaseException:
        pass


def cleanup_sqlite_connection(conn, *, rollback=False, primary=None):
    """Attempt every requested action once; preserve primary exception identity.

    Secondary BaseExceptions (including cleanup interrupts) are noted, not
    allowed to skip close or replace an exception already being propagated.
    Without a primary, raise the first cleanup failure after all attempts.
    """
    failures=[]
    for action in (('rollback','close') if rollback else ('close',)):
        try:
            getattr(conn,action)()
        except BaseException as error:
            failures.append((action,error))
    if not failures:
        return
    original=primary
    if primary is None:
        primary=failures[0][1]
    for action,error in failures:
        note_sqlite_failure(primary,action,error)
    if original is None:
        raise primary


@contextmanager
def managed_sqlite_connection(conn, *, rollback_on_error=False, rollback_on_exit=False):
    """Take ownership of an allocated handle; caller performs commits explicitly."""
    try:
        yield conn
    except BaseException as primary:
        cleanup_sqlite_connection(conn,rollback=rollback_on_error or rollback_on_exit,primary=primary)
        raise
    else:
        cleanup_sqlite_connection(conn,rollback=rollback_on_exit)
