"""Project-local paths and durable JSON persistence helpers.

The Windows launchers normally start the application from the project folder,
but services, IDEs, and shortcuts do not always preserve that working
directory.  All runtime files should therefore be anchored to this module
rather than to the process working directory.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent
DATA_DIR = PROJECT_ROOT / "data"
LOG_DIR = PROJECT_ROOT / "logs"


def project_path(*parts: str) -> Path:
    """Return an absolute path inside the installed project."""
    return PROJECT_ROOT.joinpath(*parts)


def data_path(name: str) -> Path:
    """Return an absolute path in the runtime data directory."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR / name


def print_mt5_missing_guidance() -> None:
    """One-line guidance when the MetaTrader5 package is absent.

    Shared by the entry points (v2.5.141, audit F2): the web server
    prints the same text in its startup banner; the standalone
    scanner prints it and exits, since it can do nothing without
    the feed.
    """
    print("[STARTUP] MetaTrader5 module NOT FOUND — pip install "
          "MetaTrader5 (Windows, alongside the MT5 terminal), "
          "then re-run.")


def database_error_in_chain(error) -> bool:
    """True when a sqlite3.DatabaseError sits anywhere in the chain.

    Startup entry points use this to decide whether the recovery
    guidance below applies; the failure semantics themselves are
    unchanged (v2.5.141, audit F3).
    """
    import sqlite3

    seen = set()
    current = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, sqlite3.DatabaseError):
            return True
        current = current.__cause__ or current.__context__
    return False


def print_database_recovery_guidance(db_path, error, recovery_lines) -> None:
    """Short, actionable startup message for an unreadable database.

    Fail-closed behaviour is unchanged — the database file is left
    untouched; only the user-facing surface is guided (v2.5.141,
    audit F3). ``recovery_lines`` carries the entry-point-specific
    restore steps, printed after the common block.
    """
    print(f"[STARTUP] Database could not be opened: {db_path}")
    print(f"[STARTUP] Error: {error}")
    print("[STARTUP] The database file was left untouched — nothing was "
          "overwritten or deleted.")
    for line in recovery_lines:
        print(f"[STARTUP] {line}")


def _note_cleanup_failure(primary, error, *, context):
    """Best-effort secondary diagnostics must never replace the primary."""
    try:
        detail = str(error)
    except BaseException:
        detail = '<error text unavailable>'
    try:
        primary.add_note(f'{context} failed ({type(error).__name__}): {detail}')
    except BaseException:
        pass


def _discard_temporary(path, *, primary=None):
    """Keep an active operation error; cleanup-only errors remain errors."""
    try:
        path.unlink(missing_ok=True)
    except BaseException as error:
        if primary is None:
            raise
        _note_cleanup_failure(primary, error, context='Temporary-file removal')


def atomic_write_json(path: str | os.PathLike[str], payload: Any) -> Path:
    """Durably replace a JSON file without exposing a partial document.

    A unique temporary file avoids collisions when independent scanner,
    export, and web threads persist data at the same time.  ``fsync`` makes
    the file contents durable before the atomic rename.
    """
    destination = Path(path)
    if not destination.is_absolute():
        destination = PROJECT_ROOT / destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    primary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=destination.parent,
            prefix=f".{destination.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            json.dump(
                payload, handle, indent=2, default=str, allow_nan=False
            )
            handle.flush()
            os.fsync(handle.fileno())
        _replace_with_retry(temporary, destination)
        # Persist the directory entry as well as the file contents on POSIX.
        if os.name != "nt":
            try:
                directory_fd = os.open(destination.parent, os.O_RDONLY)
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
            except OSError:
                # Some network and virtual filesystems do not permit directory
                # fsync. The atomic replace has still completed successfully.
                pass
    except BaseException as error:
        primary = error
        raise
    finally:
        if temporary is not None:
            _discard_temporary(temporary, primary=primary)
    return destination

def _replace_with_retry(source: Path, destination: Path) -> None:
    """Retry transient Windows handle contention; never unlink the destination.

    Access-denied can also be a persistent ACL/attribute failure. The bounded
    retry preserves the old document and propagates the last error in that case.
    This is not a read/modify/write lock or multi-file transaction.
    """
    delays = (0.05, 0.1, 0.2, 0.4, 0.8)
    for attempt in range(len(delays) + 1):
        try:
            os.replace(source, destination)
            return
        except OSError as exc:
            if getattr(exc, "winerror", None) not in {5, 32, 33} or attempt == len(delays):
                raise
            time.sleep(delays[attempt])


def atomic_write_text(path: str | os.PathLike[str], text: str) -> Path:
    """Publish complete UTF-8 text with the same bounded rename policy as JSON."""
    if not isinstance(text, str):
        raise ValueError('Text payload must be a string')
    destination=Path(path)
    if not destination.is_absolute():
        destination=PROJECT_ROOT/destination
    destination.parent.mkdir(parents=True,exist_ok=True)
    temporary=None
    primary=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=destination.parent,
                prefix=f'.{destination.name}.',suffix='.tmp',delete=False) as handle:
            temporary=Path(handle.name)
            handle.write(text);handle.flush();os.fsync(handle.fileno())
        _replace_with_retry(temporary,destination)
        if os.name!='nt':
            try:
                directory_fd=os.open(destination.parent,os.O_RDONLY)
                try:os.fsync(directory_fd)
                finally:os.close(directory_fd)
            except OSError:
                pass  # Same filesystem limitation as atomic_write_json.
    except BaseException as error:
        primary = error
        raise
    finally:
        if temporary is not None:
            _discard_temporary(temporary, primary=primary)
    return destination
