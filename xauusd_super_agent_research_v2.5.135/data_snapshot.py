"""User-facing data-dir snapshot / restore (v2.5.138, audit T9).

The research product's value is its accumulated history, but before
v2.5.138 the only backups were the automatic pre-migration ones. This
module snapshots the live data directory (the SQLite database via the
SQLite backup API — never a raw file copy of a live WAL database —
plus research_export.json when present) into a directory with a
SHA-256 manifest, and restores it back with hash verification.

Restore is deliberately conservative: the manifest must verify, the
current database is first preserved as a timestamped pre-restore
backup next to itself, and files are swapped in atomically. Callers
must stop the server/scanner before restoring; this module does not
coordinate with running processes.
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
    with sqlite3.connect(str(source)) as src, sqlite3.connect(str(target)) as dst:
        src.backup(dst)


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
    manifest = json.loads(manifest_path.read_text())
    if manifest.get("format") != SNAPSHOT_FORMAT:
        raise ValueError("Unsupported snapshot format")
    for name, expected in (manifest.get("files") or {}).items():
        candidate = src / name
        if not candidate.exists():
            raise ValueError(f"Snapshot is missing {name}")
        if _sha256(candidate) != expected:
            raise ValueError(f"Snapshot file failed hash verification: {name}")
    return manifest


def restore_data_dir(src, *, data_dir=None) -> dict:
    """Restore a verified snapshot into the data dir.

    The current database (if any) is preserved as
    scanner_pre_restore_<stamp>_<uuid>.db beside itself first.
    """
    data_dir = Path(data_dir) if data_dir else DATA_DIR
    src = Path(src)
    manifest = _verify_manifest(src)
    data_dir.mkdir(parents=True, exist_ok=True)
    preserved = None
    current_db = data_dir / _DB_NAME
    if _DB_NAME in (manifest.get("files") or {}) and current_db.exists():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        preserved = data_dir / f"scanner_pre_restore_{stamp}_{uuid.uuid4().hex}.db"
        _backup_db(current_db, preserved)
    for name in (manifest.get("files") or {}):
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
    return {"restored": sorted((manifest.get("files") or {}).keys()),
            "preserved_current_db": str(preserved) if preserved else None,
            "snapshot_created_utc": manifest.get("created_utc")}
