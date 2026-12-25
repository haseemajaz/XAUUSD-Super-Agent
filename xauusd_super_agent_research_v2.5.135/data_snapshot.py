"""User-facing data-dir snapshot / restore (v2.5.138, audit T9).

The research product's value is its accumulated history, but before
v2.5.138 the only backups were the automatic pre-migration ones. This
module snapshots the live data directory (the SQLite database via the
SQLite backup API — never a raw file copy of a live WAL database —
plus research_export.json when present) into a directory with a
SHA-256 manifest, and restores it back with hash verification.

Restore is deliberately conservative: the manifest must verify, the
snapshot database's schema version must not be newer than the running
code supports (checked BEFORE anything is swapped — a newer snapshot
is refused with the live data untouched; an older one restores and is
migrated by the normal init path on next open), the current database
and research export are first preserved as timestamped pre-restore
copies next to themselves, and files are swapped in atomically.
Callers must stop the server/scanner before restoring; this module
does not coordinate with running processes.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app_paths import DATA_DIR

SNAPSHOT_FORMAT = "xauusd-data-snapshot-v1"
_DB_NAME = "scanner.db"
_EXPORT_NAME = "research_export.json"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _backup_db(source: Path, target: Path) -> None:
    try:
        with sqlite3.connect(str(source)) as src, sqlite3.connect(str(target)) as dst:
            src.backup(dst)
    except sqlite3.DatabaseError as exc:
        # v2.5.165 (audit L1, shape 3): a corrupt/unreadable source
        # database fails closed with the library's ValueError refusal
        # contract instead of a raw sqlite3.DatabaseError, so the
        # CLI surfaces print the guided refusal (see snapshot_cli).
        raise ValueError(
            f"Database file could not be read (corrupt or not a "
            f"database): {source}") from exc


def snapshot_data_dir(dest, *, data_dir=None) -> dict:
    """Snapshot the data dir into dest (created; must be empty/absent)."""
    data_dir = Path(data_dir) if data_dir else DATA_DIR
    dest = Path(dest)
    if dest.exists() and any(dest.iterdir()):
        raise ValueError(f"Snapshot destination is not empty: {dest}")
    dest.mkdir(parents=True, exist_ok=True)
    files = {}
    db_source = data_dir / _DB_NAME
    if db_source.exists():
        _backup_db(db_source, dest / _DB_NAME)
        files[_DB_NAME] = _sha256(dest / _DB_NAME)
    export_source = data_dir / _EXPORT_NAME
    if export_source.exists():
        target = dest / _EXPORT_NAME
        target.write_bytes(export_source.read_bytes())
        files[_EXPORT_NAME] = _sha256(target)
    manifest = {
        "format": SNAPSHOT_FORMAT,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "files": files,
    }
    (dest / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


def _verify_manifest(src: Path) -> dict:
    manifest_path = src / "manifest.json"
    if not manifest_path.exists():
        raise ValueError(f"Not a data snapshot (no manifest.json): {src}")
    # v2.5.173 (audit L3): the manifest read and the per-file hash
    # open both assumed a regular file — a snapshot whose
    # manifest.json is a directory, or whose manifest lists a
    # directory as a file, raised a raw IsADirectoryError from
    # here, past cmd_restore's ValueError-only catch. An unreadable
    # snapshot file is the same refusal as a malformed manifest:
    # the library's ValueError contract, which _backup_db and
    # _db_schema_version already keep.
    try:
        manifest = json.loads(manifest_path.read_text())
    except OSError as exc:
        raise ValueError(
            f"Snapshot manifest could not be read: "
            f"{manifest_path}") from exc
    # v2.5.165 (audit L1, shape 1): validate the manifest shape
    # before touching it — a JSON list manifest fails on
    # manifest.get, and a non-dict "files" fails on .items(),
    # both as raw AttributeErrors. Any malformed manifest is a
    # ValueError refusal, which cmd_restore already guides.
    if not isinstance(manifest, dict):
        raise ValueError("Snapshot manifest is malformed (expected a JSON object)")
    if manifest.get("format") != SNAPSHOT_FORMAT:
        raise ValueError("Unsupported snapshot format")
    files = manifest.get("files") or {}
    if not isinstance(files, dict):
        raise ValueError("Snapshot manifest is malformed ('files' must be an object)")
    for name, expected in files.items():
        # v2.5.166 (audit L2): validate manifest filenames, not just
        # manifest shape — a hand-crafted "../../escape.txt" with a
        # matching hash passed the hash check and restore_data_dir
        # failed at the staged temp write with a raw FileNotFoundError
        # traceback. Snapshot files are flat names inside the
        # snapshot dir; anything else is a ValueError refusal, which
        # cmd_restore already turns into the guided refusal.
        if (not isinstance(name, str) or not name or name in (".", "..")
                or "/" in name or "\\" in name
                or Path(name).is_absolute()):
            raise ValueError(
                f"Snapshot manifest lists an unsafe filename: {name!r}")
        candidate = src / name
        if not candidate.exists():
            raise ValueError(f"Snapshot is missing {name}")
        try:
            digest = _sha256(candidate)
        except OSError as exc:
            raise ValueError(
                f"Snapshot file could not be read: {candidate}") \
                from exc
        if digest != expected:
            raise ValueError(f"Snapshot file failed hash verification: {name}")
    return manifest


def _db_schema_version(db_path: Path) -> int:
    """PRAGMA user_version of a database file, opened read-only."""
    try:
        with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as conn:
            return int(conn.execute("PRAGMA user_version").fetchone()[0])
    except sqlite3.DatabaseError as exc:
        # v2.5.165 (audit L1, shape 2): a corrupt snapshot database
        # whose manifest hash was re-computed to match passes the
        # hash check by construction, so the corrupt file reaches
        # this read — it fails closed with the library's ValueError
        # refusal contract instead of a raw DatabaseError.
        raise ValueError(
            f"Database file could not be read (corrupt or not a "
            f"database): {db_path}") from exc


def restore_data_dir(src, *, data_dir=None) -> dict:
    """Restore a verified snapshot into the data dir.

    The snapshot's database schema is checked before anything is
    swapped: a snapshot newer than the running code supports is
    refused (ValueError) with the live data untouched; an older one
    restores and migrates on next open via init_db. The current
    database (if any) is preserved as
    scanner_pre_restore_<stamp>_<uuid>.db beside itself first, and the
    current research export as research_export_pre_restore_<stamp>_
    <uuid>.json.
    """
    data_dir = Path(data_dir) if data_dir else DATA_DIR
    src = Path(src)
    manifest = _verify_manifest(src)
    files = manifest.get("files") or {}
    if _DB_NAME in files:
        # Lazy import: database is the schema authority; importing it
        # at module load would cycle (server imports both).
        from database import SCHEMA_VERSION
        version = _db_schema_version(src / _DB_NAME)
        if version > SCHEMA_VERSION:
            raise ValueError(
                f"Snapshot database schema {version} is newer than the "
                f"supported {SCHEMA_VERSION}; restore refused and the "
                "live data was not touched. Upgrade the app first.")
    data_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    preserved = None
    current_db = data_dir / _DB_NAME
    if _DB_NAME in files and current_db.exists():
        preserved = data_dir / f"scanner_pre_restore_{stamp}_{uuid.uuid4().hex}.db"
        _backup_db(current_db, preserved)
    preserved_export = None
    current_export = data_dir / _EXPORT_NAME
    if _EXPORT_NAME in files and current_export.exists():
        preserved_export = data_dir / f"research_export_pre_restore_{stamp}_{uuid.uuid4().hex}.json"
        preserved_export.write_bytes(current_export.read_bytes())
    for name in files:
        staged = data_dir / f".restore-{name}-{uuid.uuid4().hex}.tmp"
        staged.write_bytes((src / name).read_bytes())
        os.replace(staged, data_dir / name)
        if name == _DB_NAME:
            # The snapshot is a standalone database (backup API output).
            # Any WAL/SHM sidecars of the replaced live database must
            # not be replayed over it.
            for suffix in ("-wal", "-shm"):
                sidecar = data_dir / f"{name}{suffix}"
                if sidecar.exists():
                    sidecar.unlink()
    return {"restored": sorted(files.keys()),
            "preserved_current_db": str(preserved) if preserved else None,
            "preserved_current_export": str(preserved_export) if preserved_export else None,
            "snapshot_created_utc": manifest.get("created_utc")}
