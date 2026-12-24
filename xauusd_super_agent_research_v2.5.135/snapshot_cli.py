"""Create, list and restore data-dir snapshots (v2.5.139, Bundle C).

User-facing surface for data_snapshot.py. A snapshot captures the
research database (via the SQLite backup API, safe while the app is
running) plus research_export.json, with a SHA-256 manifest.

    python snapshot_cli.py create [--name NAME]
    python snapshot_cli.py list
    python snapshot_cli.py restore NAME_OR_PATH

Snapshots live in <data-dir>/snapshots/. Restore is deliberately
strict: it refuses while a server or scanner started the standard way
holds the runtime lease for the data directory (stop START.bat /
START_SCANNER.bat first — there is no override, because swapping the
database under a running process would corrupt its view of history).
Scope of that guard, stated exactly (v2.5.140 T4): the lease is taken
by the server/scanner entry points; tools that write the data
directory directly without those entry points (ledger_cli, ad-hoc
database.py scripts) do NOT hold the lease and are not detected —
stop those too before restoring. data_snapshot refuses
snapshots whose database schema is newer than this build supports
before anything is swapped. The current database and export are
preserved beside themselves on every restore. See DOCS.html
("Backups & snapshots") for the user guide.
"""
import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

from app_paths import DATA_DIR
from data_snapshot import (
    _DB_NAME,
    _EXPORT_NAME,
    _db_schema_version,
    restore_data_dir,
    snapshot_data_dir,
)
from runtime_lease import RuntimeLease

_SNAPSHOTS = "snapshots"
_LEASE_NAME = ".scanner_runtime.lock"


def _snapshots_dir(data_dir):
    return Path(data_dir) / _SNAPSHOTS


def _validate_snapshot_name(name):
    """A snapshot name is one flat filename, nothing more.

    v2.5.166 (audit L1): cmd_create used the name as a raw path
    component, so "../evil-snap" landed in the data dir itself and
    an absolute name landed anywhere on disk — outside snapshots/,
    invisible to list/restore, so the operator believed they held a
    snapshot they could not restore. Reject separators, absolute
    paths and "." / ".." components with the library's ValueError
    refusal, which cmd_create turns into the guided refusal.
    """
    if (not name or name in (".", "..") or "/" in name or "\\" in name
            or Path(name).is_absolute()):
        raise ValueError(
            f"Snapshot name must be a single filename, not a path: {name!r}")
    # v2.5.171 (audit L3): the cap is a byte length, not a character
    # count — a 300-char name raised OSError: [Errno 36] File name too
    # long from the unguarded Path.exists() calls in cmd_create and
    # _resolve_snapshot. A 255-byte name creates cleanly, so the
    # boundary is the filesystem's 255-byte filename limit; reject
    # above it here, with the same ValueError the separator check
    # raises, so both create and restore refuse cleanly through
    # their existing one-line paths.
    if len(name.encode("utf-8")) > 255:
        raise ValueError(
            f"Snapshot name must be at most 255 bytes long: {name!r} "
            f"is {len(name.encode('utf-8'))} bytes")


def _resolve_snapshot(data_dir, name_or_path):
    candidate = Path(name_or_path)
    if candidate.exists():
        return candidate
    return _snapshots_dir(data_dir) / name_or_path


def cmd_create(args):
    data_dir = Path(args.data_dir)
    name = args.name or "snapshot-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    try:
        _validate_snapshot_name(name)
    except ValueError as exc:
        # v2.5.166 (audit L1): an unsafe name is refused before any
        # path is built from it — same one-line refusal shape as the
        # corrupt-input refusal below, exit 1, nothing created.
        raise SystemExit(
            f"Snapshot create refused: {exc}. No snapshot was "
            "created and the live data was left untouched — see "
            "DOCS.html, 'Backups & snapshots'.")
    dest = _snapshots_dir(data_dir) / name
    # Files already in dest before this call (an empty pre-existing
    # dir, or a non-empty one the library refuses) are not ours to
    # remove on failure — only files this create may have written.
    existed = dest.exists()
    # v2.5.172 (audit L1): `dest.exists()` is true when
    # snapshots/<name> is a *file*, and `dest.iterdir()` then
    # raised a raw NotADirectoryError traceback. Iterate only
    # when the destination is a directory; a file-valued dest
    # falls through to snapshot_data_dir, whose own iterdir
    # raises NotADirectoryError — an OSError the catch below
    # already guides into "Snapshot create refused", exit 1.
    pre_existing = {p.name for p in dest.iterdir()} if dest.is_dir() else set()
    try:
        manifest = snapshot_data_dir(dest, data_dir=data_dir)
    except (ValueError, OSError) as exc:
        # v2.5.165 (audit L1, shape 3): a corrupt source database
        # fails closed with a one-line refusal instead of a raw
        # traceback, and the partial snapshot dir is removed so no
        # litter is left behind (the manifest is written last, so
        # on failure the dir holds at most a partial DB copy).
        # Semantics unchanged — exit 1, live data untouched.
        # v2.5.167 (audit L3): OSError joins the catch — a
        # --data-dir pointing at a file raises NotADirectoryError
        # from the mkdir inside snapshot_data_dir, and that is the
        # same guided refusal, not a traceback. The partial-dir
        # cleanup below is safe here: dest was never created, so
        # dest.exists() is False and the else branch only probes
        # dest/<file> paths, which do not exist either.
        if not existed and dest.exists():
            shutil.rmtree(dest, ignore_errors=True)
        else:
            for leftover in (_DB_NAME, _EXPORT_NAME):
                if leftover not in pre_existing:
                    partial = dest / leftover
                    if partial.exists():
                        partial.unlink()
        raise SystemExit(
            f"Snapshot create refused: {exc}. No snapshot was "
            "created and the live data was left untouched — see "
            "DOCS.html, 'Backups & snapshots'.")
    return {"created": str(dest), "name": name,
            "created_utc": manifest["created_utc"], "files": sorted(manifest["files"])}


def cmd_list(args):
    data_dir = Path(args.data_dir)
    entries = []
    root = _snapshots_dir(data_dir)
    # v2.5.170 (audit L1): `root.exists()` is true when `snapshots/`
    # is a *file*, and `root.iterdir()` then raised a raw
    # NotADirectoryError traceback. Iterate only when the root is a
    # directory; a file-valued root lists as empty, matching the
    # missing-dir shape (and the --data-dir-a-file shape, which
    # already returns {"snapshots": []}).
    if root.is_dir():
        for child in sorted(root.iterdir()):
            manifest_path = child / "manifest.json"
            if not manifest_path.exists():
                continue
            try:
                manifest = json.loads(manifest_path.read_text())
            except (ValueError, OSError):
                # v2.5.167 (audit L4): an unparseable manifest
                # (JSONDecodeError is a ValueError; an unreadable
                # file is an OSError) must not fail the whole list
                # — the damaged snapshot is still listed, with
                # unknown metadata, so the operator sees it exists.
                manifest = None
            if not isinstance(manifest, dict):
                # v2.5.167 (audit L4): a JSON-list manifest (or any
                # other non-object) is listed the same way, with
                # schema_version null following the corrupt-DB
                # precedent in this function.
                entries.append({"name": child.name, "path": str(child),
                                "created_utc": None, "files": [],
                                "schema_version": None})
                continue
            files = manifest.get("files")
            # A non-dict "files" (v2.5.165 validated this shape in
            # _verify_manifest for restore, but list must tolerate
            # it too) lists with unknown files rather than failing
            # .keys() with a raw AttributeError.
            entry = {"name": child.name, "path": str(child),
                     "created_utc": manifest.get("created_utc"),
                     "files": sorted(files.keys())
                     if isinstance(files, dict) else []}
            dbfile = child / "scanner.db"
            if dbfile.exists():
                try:
                    entry["schema_version"] = _db_schema_version(dbfile)
                except ValueError:
                    # v2.5.165: _db_schema_version now raises
                    # ValueError (not a raw DatabaseError) for a
                    # corrupt snapshot database — list must not
                    # traceback on one bad snapshot; the version is
                    # simply unknown and restore still refuses it
                    # cleanly through the guided path.
                    entry["schema_version"] = None
            entries.append(entry)
    return {"snapshots": entries}


def cmd_restore(args):
    data_dir = Path(args.data_dir)
    # v2.5.171 (audit L3): restore accepts "snapshot name or path".
    # A bare name goes through the same validator create uses, so an
    # over-long name refuses with the same one-line shape instead of
    # the raw OSError from candidate.exists() inside
    # _resolve_snapshot; a path argument is resolved as-is, and any
    # OSError from the resolve itself (e.g. an over-long component
    # in the path) is guided the same way. Semantics unchanged —
    # exit 1, live data untouched.
    if ("/" not in args.snapshot and "\\" not in args.snapshot
            and not Path(args.snapshot).is_absolute()):
        try:
            _validate_snapshot_name(args.snapshot)
        except ValueError as exc:
            raise SystemExit(
                f"Restore refused: {exc}. The live database was left "
                "untouched — see DOCS.html, 'Backups & snapshots', or "
                "restore a different snapshot.")
    try:
        src = _resolve_snapshot(data_dir, args.snapshot)
    except OSError as exc:
        raise SystemExit(
            f"Restore refused: cannot resolve snapshot "
            f"{args.snapshot!r}: {exc}. The live database was left "
            "untouched — see DOCS.html, 'Backups & snapshots', or "
            "restore a different snapshot.")
    if not src.exists():
        raise SystemExit(f"No such snapshot: {args.snapshot}")
    # Refuse while a standard server/scanner owns the data directory.
    # The OS lock is released when the owning process exits, so holding
    # it here proves a live lease-holder; acquiring it proves no
    # lease-holder is running. Lease-less direct writers are outside
    # this guard's scope (see module docstring).
    lease = RuntimeLease(data_dir / _LEASE_NAME)
    try:
        lease.acquire()
    except RuntimeError:
        raise SystemExit(
            "A server or scanner is running on this data directory. "
            "Stop it (START.bat / START_SCANNER.bat) before restoring; "
            "restoring under a running process is refused. (This check "
            "covers the app's runtime lease; also stop any tool writing "
            "the data directory directly, e.g. ledger_cli.)")
    lease.close()
    try:
        return restore_data_dir(src, data_dir=data_dir)
    except ValueError as exc:
        # v2.5.164 (audit L2): a refused restore fails closed with
        # a one-line refusal and the recovery pointer instead of a
        # raw traceback. The library keeps raising ValueError (its
        # docstring promises it); only this CLI surface is guided.
        # Semantics unchanged — exit 1, live data untouched.
        raise SystemExit(
            f"Restore refused: {exc}. The live database was left "
            "untouched — see DOCS.html, 'Backups & snapshots', or "
            "restore a different snapshot.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default=str(DATA_DIR),
                        help="data directory (default: the app data dir)")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create", help="snapshot the current data dir")
    create.add_argument("--name", help="snapshot name (default: UTC timestamp)")
    create.set_defaults(fn=cmd_create)
    listing = sub.add_parser("list", help="list snapshots")
    listing.set_defaults(fn=cmd_list)
    restore = sub.add_parser("restore", help="restore a snapshot (app must be stopped)")
    restore.add_argument("snapshot", help="snapshot name or path")
    restore.set_defaults(fn=cmd_restore)
    args = parser.parse_args(argv)
    result = args.fn(args)
    print(json.dumps(result, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
