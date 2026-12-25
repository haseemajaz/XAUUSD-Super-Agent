"""First-run self-check (v2.5.142, FE6): python doctor_cli.py.

Bundle A (v2.5.141) made every startup *failure* honest, one problem
at a time, at the moment it happened. This is the pre-flight version:
one command that checks the whole list up front — Python, the pinned
dependencies, MetaTrader5, both databases, the data directory, the
dashboard port, the webhook configuration and its recorded
outcome history, the scan-cycle journals in both databases, the
research journal's trends and streaks, and the files the setup
docs name — and prints a
PASS / WARN / FAIL line for each with the same actionable wording the
startup paths use.

Read-only by design, and by test: databases are opened through a
read-only SQLite URI (percent-quoted, so a data-dir path holding
``#``, ``%`` or spaces opens the real file and creates nothing)
and only PRAGMA/SELECT reads are issued, so the check itself can
never migrate, repair or mutate them (the v2.5.141 F3 lesson
applied to the checker). A closed database (no live ``-wal`` /
``-journal`` sidecar) is opened ``immutable=1`` as well, so the
check leaves no ``-shm``/``-wal`` sidecars behind and still reads
a database sitting in a read-only directory; a live WAL is read
through its existing sidecars with ``mode=ro`` and nothing is
removed. "Left untouched" covers the database file and, for a
closed database, its directory. No network access, no
MetaTrader5 connection attempt (import check only), no execution
surface.

    python doctor_cli.py [--data-dir DIR] [--port N]

    python doctor_cli.py --prune-journal-days [DAYS]

The prune flag is the one deliberate exception to the read-only
posture, and it is opt-in only: after the checks it deletes
scan-cycle journal rows older than DAYS days (90 when no number
is given, floored at the 30-day served window) from both
databases, never deleting staged, future-dated or unparseable
rows, and prints exactly what was deleted, retained and skipped
per store. Without the flag the doctor deletes nothing.

Exit code is 0 when no check FAILs, 1 otherwise. WARN lines (a
database that does not exist yet, MetaTrader5 absent on a machine
that has not installed it) do not fail the run — they are the normal
state of a fresh install, and each says what to do next.
"""
import argparse
import math
import os
import importlib
import re
import socket
import sqlite3
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

from app_paths import DATA_DIR, PROJECT_ROOT

PASS, WARN, FAIL = "PASS", "WARN", "FAIL"

# Distribution name -> import name, for the pinned requirements whose
# module name differs from the package name.
_IMPORT_NAMES = {"flask-cors": "flask_cors"}
# Packages whose absence degrades an optional surface instead of
# blocking the app: MetaTrader5 is handled separately (its own check);
# win10toast only drives the scanner's desktop toast, which alerts.py
# already treats as best-effort.
_OPTIONAL = {"win10toast"}

_FILE_TOKEN = re.compile(
    r"[A-Za-z0-9_.\-/]+\.(?:bat|py|md|html|txt|json|csv|cjs|js)\b")


def _line(status, check, detail):
    return {"status": status, "check": check, "detail": detail}


def check_python():
    version = sys.version_info
    text = f"Python {version.major}.{version.minor}.{version.micro}"
    if version < (3, 10):
        return _line(FAIL, "python", f"{text} — this project needs "
                                     "Python 3.10+ (3.12 is the validated "
                                     "version). Install it, then re-run.")
    if version < (3, 12):
        return _line(WARN, "python", f"{text} — workable, but 3.12 is the "
                                     "validated version for this release.")
    return _line(PASS, "python", text)


def _requirements_pins(root):
    pins = []
    req = Path(root) / "requirements.txt"
    if not req.exists():
        return pins
    for raw in req.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        name = line.split("==")[0].split(";")[0].strip()
        if name:
            pins.append(name)
    return pins


def check_dependencies(root):
    lines = []
    for name in _requirements_pins(root):
        if name == "MetaTrader5":
            continue  # its own check, with the shared guidance wording
        module = _IMPORT_NAMES.get(name, name.replace("-", "_"))
        try:
            importlib.import_module(module)
        except Exception:
            if name in _OPTIONAL:
                lines.append(_line(WARN, f"dependency:{name}",
                                   "not importable — optional surface "
                                   "degrades (desktop toast); the app "
                                   "still runs."))
            else:
                lines.append(_line(FAIL, f"dependency:{name}",
                                   "not importable — run SETUP_WINDOWS.bat "
                                   "(it installs the pinned "
                                   "requirements.txt), then re-run."))
        else:
            lines.append(_line(PASS, f"dependency:{name}", "importable"))
    return lines


def check_mt5():
    try:
        importlib.import_module("MetaTrader5")
    except Exception:
        return _line(WARN, "metatrader5",
                     "MetaTrader5 module NOT FOUND — pip install "
                     "MetaTrader5 (Windows, alongside the MT5 terminal), "
                     "then re-run. (Same guidance the entry points print; "
                     "the scanner cannot run without it, the web app "
                     "starts but has no feed.)")
    return _line(PASS, "metatrader5",
                 "importable (import check only — no connection attempted)")


# Lock wait for the read-only probes. Without it a locked database
# stalls each probe for sqlite3's 5s default (~15s for a full run);
# the doctor is a pre-flight check, so one second is plenty to tell
# "locked" from "readable" (v2.5.151 Bundle A).
_CONNECT_TIMEOUT_SECONDS = 1.0


def _ro_uri(path, immutable=False):
    """Read-only SQLite URI for path, percent-quoted.

    The path must be quoted (v2.5.151 Bundle A, B-L2): a ``#`` in
    the data-dir path otherwise starts a URI fragment, swallowing
    ``mode=ro`` so the doctor created a stray empty file at the
    truncated path and PASSed against it; ``%41``/``%20`` decoded
    to a different directory. quote() keeps ``/`` separators and
    the Windows drive-letter ``:``."""
    uri = "file:" + urllib.parse.quote(Path(path).as_posix(),
                                       safe="/:") + "?mode=ro"
    if immutable:
        uri += "&immutable=1"
    return uri


def _has_live_sidecar(path):
    """True when a -wal with content or a -journal sits beside path.

    Only then must the read go through SQLite's locking/WAL
    machinery (mode=ro, existing sidecars). A closed database —
    the app's normal state when the doctor runs — has neither, so
    it can be opened immutable=1: no -shm/-wal sidecars created,
    and a read-only directory still reads (B-L3). Any doubt
    (stat failure) answers True, the conservative mode=ro path."""
    try:
        wal = Path(str(path) + "-wal")
        if wal.exists() and wal.stat().st_size > 0:
            return True
        return Path(str(path) + "-journal").exists()
    except OSError:
        return True


def _connect_readonly(path, immutable=None):
    """Open path read-only; return (connection, immutable_used).

    immutable defaults to "no live sidecar" (see
    _has_live_sidecar); pass False to force the locking mode=ro
    read (the integrity retry in _probe_database)."""
    if immutable is None:
        immutable = not _has_live_sidecar(path)
    conn = sqlite3.connect(_ro_uri(path, immutable), uri=True,
                           timeout=_CONNECT_TIMEOUT_SECONDS)
    return conn, immutable


def _probe_database(path, supported_version, label, missing_advice,
                    corrupt_advice):
    """Read-only open + PRAGMA reads. Never creates, migrates or writes."""
    path = Path(path)
    if path.is_dir():
        return _line(FAIL, label, f"{path.name} is a directory, not "
                                  "a database file — the app cannot "
                                  "use it. The directory was left "
                                  "untouched; move it aside (do not "
                                  "delete it) and let the app create "
                                  "the database, or restore a backup "
                                  "in its place.")
    if not path.exists() or path.stat().st_size == 0:
        return _line(WARN, label, f"not present yet ({path.name}) — "
                                  f"{missing_advice}")

    def _read(immutable=None):
        conn, used_immutable = _connect_readonly(path, immutable)
        try:
            quick = conn.execute("PRAGMA quick_check").fetchone()[0]
            version = int(conn.execute(
                "PRAGMA user_version").fetchone()[0])
        finally:
            conn.close()
        return quick, version, used_immutable

    try:
        quick, version, used_immutable = _read()
        if quick != "ok" and used_immutable:
            # An immutable read assumes the file is not changing
            # under it; if a writer checkpointed mid-read the
            # integrity verdict could be spurious. Re-check once
            # through the locking read before reporting FAIL.
            try:
                quick, version, _ = _read(immutable=False)
            except sqlite3.Error:
                pass  # keep the immutable verdict
    except sqlite3.Error as exc:
        return _line(FAIL, label, f"could not be opened read-only: {exc}. "
                                  f"{corrupt_advice}")
    if quick != "ok":
        return _line(FAIL, label, f"integrity check reported '{quick}'. "
                                  f"{corrupt_advice}")
    if version > supported_version:
        return _line(FAIL, label, f"schema v{version} is newer than this "
                                  f"build supports (v{supported_version}) — "
                                  "upgrade the app; do not edit the file.")
    return _line(PASS, label, f"opens read-only; integrity ok; "
                              f"schema v{version} (supported "
                              f"v{supported_version})")


def check_databases(data_dir):
    import database
    import trade_ledger
    data_dir = Path(data_dir)
    return [
        _probe_database(
            data_dir / "scanner.db", database.SCHEMA_VERSION,
            "database:research",
            "it is created on first start.",
            "The file was left untouched. Recovery: python "
            "snapshot_cli.py restore NAME, or roll back a "
            "scanner_pre_migration_v*.db backup beside it — see "
            "DOCS.html, 'Backups & snapshots'."),
        _probe_database(
            data_dir / "super_agent.db", trade_ledger.SCHEMA_VERSION,
            "database:ledger",
            "the standalone scanner creates it on first run.",
            "The file was left untouched. Recovery: restore a "
            "super_agent_pre_migration_v*.db backup beside the ledger, "
            "or move the damaged file aside (do not delete it) and let "
            "the scanner start a fresh ledger."),
    ]


def _fmt_number(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("non-finite stored value")
    # Integral values print exactly at sane magnitudes; a corrupt
    # stored extreme (1e308) must not print as a ~300-digit integer
    # — %g gives the honest scientific form (v2.5.151 Bundle A).
    if number == int(number) and abs(number) < 1e15:
        return str(int(number))
    return f"{number:g}"


def check_coverage(data_dir):
    """Quote-coverage thresholds + observed extremes (v2.5.150 C).

    Parity with the digest/dashboard: the provisional thresholds
    (single-sourced from quote_coverage.thresholds(), always
    labelled provisional) and the observed gap/sample extremes they
    will be judged against. The extremes are read here, through the
    doctor's own read-only URI against --data-dir — deliberately
    not the database module's observed-stats helper, which reads
    the app's configured DB path and would ignore --data-dir.
    Read-only, no network; nothing is reclassified and no
    threshold changes.

    Status posture: this is an informational line. A missing
    database or no coverage records yet is the normal fresh-install
    state (PASS, with the unavailable extremes said plainly — the
    database line already WARNs). A database that exists but whose
    coverage records cannot be read is a WARN; the database line
    carries the integrity verdict and recovery advice."""
    import quote_coverage
    thresholds = quote_coverage.thresholds()
    head = ("provisional coverage thresholds: at least "
            f"{thresholds['min_samples']} samples and no gap over "
            f"{_fmt_number(thresholds['max_gap_seconds'])}s for a "
            "completely covered window — not yet validated against "
            "a real feed; ")
    path = Path(data_dir) / "scanner.db"
    if path.is_dir():
        return _line(WARN, "coverage",
                     head + "observed extremes unavailable — "
                     "scanner.db is a directory, not a database "
                     "file; see the database check above.")
    if not path.exists() or path.stat().st_size == 0:
        return _line(PASS, "coverage",
                     head + "observed extremes unavailable — no "
                     "research database yet (scanner.db), so no "
                     "coverage records to judge them against.")
    try:
        conn, _immutable = _connect_readonly(path)
        try:
            row = conn.execute(
                "SELECT COUNT(*) AS records,"
                " MAX(max_gap_seconds) AS largest_gap,"
                " MIN(sample_count) AS fewest_samples"
                " FROM setup_coverage"
                " WHERE coverage_version>=1").fetchone()
        finally:
            conn.close()
        records = int(row[0]) if row else 0
        observed = None
        if records:
            # Formatted inside the try: corrupt stored extremes
            # (text, non-finite) are reported unavailable, never
            # guessed at. Finite values report as stored, exactly
            # like the digest — including a corrupt negative gap.
            # A NULL extreme is missing data, said plainly, never
            # presented as a measured 0 (v2.5.151 Bundle A).
            gap = ("largest in-window gap not recorded (NULL)"
                   if row[1] is None else
                   f"largest in-window gap {_fmt_number(row[1])}s")
            samples = ("fewest samples in a window not recorded "
                       "(NULL)" if row[2] is None else
                       f"fewest samples in a window "
                       f"{_fmt_number(row[2])}")
            observed = (f"observed over {records} coverage "
                        f"records: {gap}, {samples}.")
    except (sqlite3.Error, TypeError, ValueError, OverflowError) \
            as exc:
        return _line(WARN, "coverage",
                     head + "observed extremes unavailable — "
                     f"scanner.db coverage records could not be "
                     f"read read-only ({exc}); see the database "
                     "check above. The file was left untouched.")
    if observed is None:
        return _line(PASS, "coverage",
                     head + "observed extremes unavailable — no "
                     "coverage records (coverage_version>=1) stored "
                     "yet to judge them against.")
    return _line(PASS, "coverage", head + observed)


def _fmt_age(seconds):
    """Compact age for the journal line: largest two units."""
    total = int(seconds)
    if total < 60:
        return f"{total}s"
    if total < 3600:
        return f"{total // 60}m"
    if total < 86400:
        hours, minutes = divmod(total // 60, 60)
        return f"{hours}h" + (f" {minutes}m" if minutes else "")
    days, hours = divmod(total // 3600, 24)
    return f"{days}d" + (f" {hours}h" if hours else "")


def _journal_store_line(path, label, now):
    """One store's journal summary; (text, warn) — never raises.

    Read through the doctor's own read-only URI against
    --data-dir (percent-quoted, immutable when closed), exactly
    like the coverage check: the database modules' journal reads
    use the app's configured paths and would ignore --data-dir.
    A missing/empty database is the fresh-install state (no
    warning — the database line already WARNs); a database that
    exists but whose journal cannot be read, future-dated or
    unparseable start stamps (the rows Bundle A's windows
    exclude — this line is where that exclusion is surfaced),
    and states outside the journal vocabulary all warn. Stored
    state strings are counted, never echoed."""
    from ledger_identity import stored_stamp
    path = Path(path)
    if path.is_dir():
        return (f"{label} journal unavailable — {path.name} is a "
                "directory, not a database file; see the database "
                "check above", True)
    if not path.exists() or path.stat().st_size == 0:
        return (f"{label} journal: no {path.name} yet, so no "
                "cycles recorded", False)
    try:
        conn, _immutable = _connect_readonly(path)
        try:
            rows = conn.execute(
                "SELECT state,started_utc FROM scan_cycles").fetchall()
        finally:
            conn.close()
    except sqlite3.Error as exc:
        return (f"{label} journal unavailable — {path.name} "
                f"scan_cycles could not be read read-only ({exc}); "
                "see the database check above. The file was left "
                "untouched", True)
    counts = {"committed": 0, "committed_after_recovery": 0,
              "recovered_incomplete": 0, "staged": 0, "other": 0}
    future = unparseable = 0
    staged_starts = []
    starts = []
    for state, started in rows:
        counts[state if state in counts else "other"] += 1
        try:
            instant = stored_stamp(started, "journal timestamp")
        except (ValueError, TypeError, OverflowError):
            unparseable += 1
            continue
        starts.append(instant)
        if instant > now:
            future += 1
        if state == "staged":
            staged_starts.append(instant)
    text = (f"{label} journal: {len(rows)} cycles "
            f"({counts['committed']} committed, "
            f"{counts['committed_after_recovery']} committed after "
            f"recovery, {counts['recovered_incomplete']} recovered "
            f"incomplete, {counts['staged']} staged"
            + (f", {counts['other']} in an unrecognised state"
               if counts["other"] else "")
            + ")")
    # v2.5.153 Bundle C (audit F4): the oldest cycle's age, so a
    # retention prune is observable — after a prune the oldest
    # stamp moves forward; a prune that deleted nothing leaves it
    # exactly where it was. Only parseable stamps can age; a store
    # whose rows all carry unparseable stamps says so instead of
    # inventing an age.
    if starts:
        oldest = min(starts)
        if oldest > now:
            text += (f"; oldest cycle is future-dated "
                     f"({_fmt_age((oldest - now).total_seconds())} "
                     f"ahead of this clock)")
        else:
            text += (f"; oldest cycle started "
                     f"{_fmt_age((now - oldest).total_seconds())} ago")
    elif rows:
        text += ("; oldest cycle start unavailable (no parseable "
                 "start stamp)")
    if not counts["staged"]:
        text += "; no staged cycles"
    elif not staged_starts:
        text += ("; oldest staged age unavailable (unparseable "
                 "start stamp)")
    else:
        oldest = min(staged_starts)
        if oldest > now:
            text += ("; oldest staged cycle is future-dated "
                     f"({_fmt_age((oldest - now).total_seconds())} "
                     "ahead of this clock)")
        else:
            text += ("; oldest staged cycle started "
                     f"{_fmt_age((now - oldest).total_seconds())} ago")
    if future or unparseable:
        text += (f"; {future} future-dated and {unparseable} "
                 "unparseable start stamp(s) — such rows appear in "
                 "the unwindowed journal list but in no time window "
                 "or digest period")
    warn = bool(future or unparseable or counts["other"])
    return text, warn


def _window_split(bucket):
    """(ready, withheld, other) for one window's by-state bucket.

    Same logic as digest_cli._window_split (v2.5.155 Bundle C):
    ready is committed + committed_after_recovery, withheld is
    recovered_incomplete + staged — the same split the streak
    walk uses — and anything outside the vocabulary counts under
    "other", never upgraded. Returns None when the bucket is
    malformed (a named count missing or negative), so the caller
    renders the line unavailable instead of invented numbers.
    Kept as a local copy, not an import, so doctor_cli stays a
    standalone CLI over its own read-only --data-dir read.
    """
    if not isinstance(bucket, dict):
        return None
    values = []
    for key in ("committed", "committed_after_recovery",
                "recovered_incomplete", "staged"):
        value = bucket.get(key)
        if not isinstance(value, int) or value < 0:
            return None
        values.append(value)
    other = bucket.get("other", 0)
    if not isinstance(other, int) or other < 0:
        return None
    return (values[0] + values[1], values[2] + values[3], other)


def check_journal(data_dir, now=None):
    """Scan-cycle journal line for both stores (v2.5.152 C).

    Audit section 5c: the doctor had no journal check at all.
    One line covering the research database (scanner.db, the
    dashboard panel's journal) and the standalone scanner's
    ledger (super_agent.db): state counts, oldest staged age,
    and the future/unparseable start-stamp count that surfaces
    Bundle A's window exclusion. Informational posture like the
    coverage line: missing databases are the normal fresh
    install (PASS, said plainly, nothing created); anomalies
    WARN, never FAIL — the database lines carry integrity."""
    moment = now or datetime.now(timezone.utc)
    research, research_warn = _journal_store_line(
        Path(data_dir) / "scanner.db", "research", moment)
    ledger, ledger_warn = _journal_store_line(
        Path(data_dir) / "super_agent.db", "ledger", moment)
    status = WARN if (research_warn or ledger_warn) else PASS
    return _line(status, "journal", research + ". " + ledger + ".")


def check_journal_trends(data_dir, now=None):
    """Research-journal trends/streak line (v2.5.155 Bundle C).

    Audit section 5: the doctor had no trends check at all while
    the digest and the panel already rendered one. This line
    prints the per-window totals and the ready/withheld run from
    the same journal_trends() aggregation the panel and the
    digest use — the shared journal_trends_from_rows() helper,
    fed by the doctor's own read-only URI against --data-dir
    (the database module's journal_trends() reads the app's
    configured path and would ignore --data-dir, exactly as the
    journal and coverage checks note). v2.5.156 Bundle C (audit
    L1): each window also shows its ready/withheld split from
    the same by-state bucket the digest renders, so the doctor
    and the digest agree per window; the prior window stays a
    total, as before.

    The doctor is a one-shot CLI, not a 30s poll, so computing
    trends here pays no per-poll cost and does not touch the
    server's on-demand/cached discipline (Bundle A): the read is
    one SELECT over the research journal only — the ledger has
    no trends aggregation — and the doctor stays read-only (no
    pruning unless its existing opt-in flag is given).

    Scope note for the wording: the doctor reads the whole
    journal, so its ``excluded`` counts every future-dated or
    unparseable row in the table — unlike the panel/digest,
    whose bounded read counts only the rows it sees — and the
    line says so plainly, without the panel's "within the served
    windows" qualifier. A run whose newest cycle is over a day
    old is the latest run, not a current one, and WARNs — that
    staleness is the point of the line. A run with no age renders
    the section unavailable (Bundle A, audit I2), never
    "Current run". v2.5.157 Bundle A (audit L3): when the newest
    row the streak walk sees is in an unrecognised state, the
    line discloses it instead of a bare "No current run.".
    Status posture like the journal line: a
    missing database is the normal fresh install (PASS, said
    plainly, nothing created); anomalies WARN, never FAIL — the
    database lines carry integrity."""
    import database
    moment = now or datetime.now(timezone.utc)
    path = Path(data_dir) / "scanner.db"
    if path.is_dir():
        return _line(WARN, "journal-trends",
                     "journal trends unavailable — scanner.db is a "
                     "directory, not a database file; see the "
                     "database check above.")
    if not path.exists() or path.stat().st_size == 0:
        return _line(PASS, "journal-trends",
                     "journal trends unavailable — no scanner.db "
                     "yet, so no cycles to trend; the research "
                     "journal has no rows.")
    try:
        conn, _immutable = _connect_readonly(path)
        try:
            rows = conn.execute(
                "SELECT state,started_utc FROM scan_cycles").fetchall()
        finally:
            conn.close()
    except sqlite3.Error as exc:
        return _line(WARN, "journal-trends",
                     "journal trends unavailable — scanner.db "
                     "scan_cycles could not be read read-only "
                     f"({exc}); see the database check above. The "
                     "file was left untouched.")
    try:
        trends = database.journal_trends_from_rows(rows, moment)
    except Exception as exc:  # noqa: BLE001 -- operator-facing
        return _line(WARN, "journal-trends",
                     "journal trends unavailable — the research "
                     f"journal could not be aggregated ({exc}); "
                     "see the database check above.")
    labels = {"24h": "last 24 hours", "7d": "last 7 days",
              "30d": "last 30 days"}
    window_parts = []
    for name, label in labels.items():
        window = trends["windows"][name]
        # v2.5.156 Bundle C (audit L1): each window shows its
        # ready/withheld split, not just its total — the split
        # already exists in the aggregation's by-state bucket,
        # the same _window_split logic the digest uses. The prior
        # window stays a total, as before; an unrecognised state
        # is stated per window, never echoed. A malformed bucket
        # renders the line unavailable, never a zero split.
        split = _window_split(window.get("current"))
        if split is None:
            return _line(WARN, "journal-trends",
                         "journal trends unavailable — the trends "
                         "payload is malformed (a window's by-state "
                         "bucket is incomplete); see the database "
                         "check above.")
        ready_n, withheld_n, other_n = split
        part = (f"{label}: {window['current_total']} cycles "
                f"({ready_n} ready, {withheld_n} withheld; "
                f"prior {window['prior_total']})")
        if other_n:
            part = (f"{label}: {window['current_total']} cycles "
                    f"({ready_n} ready, {withheld_n} withheld, "
                    f"{other_n} in an unrecognised state; "
                    f"prior {window['prior_total']})")
        window_parts.append(part)
    streaks = trends["streaks"]
    ready = streaks["ready"]
    withheld = streaks["withheld"]
    age = trends["streak_newest_age_seconds"]
    if (ready > 0 or withheld > 0) and age is None:
        return _line(WARN, "journal-trends",
                     "journal trends unavailable — the trends "
                     "payload is malformed (a run with no age); "
                     "see the database check above.")
    if ready == 0 and withheld == 0:
        # v2.5.157 Bundle A (audit L3): when the newest row the
        # streak walk sees is in an unrecognised state, disclose
        # it instead of a bare "No current run." — the same
        # wording the panel and the digest render. The flag
        # comes from the doctor's own aggregation read, so it is
        # always present here; a run that exists is rendered as
        # before (the flag can only be set when no run started).
        run = ("No current run — the newest cycle is in an "
               "unrecognised state."
               if trends.get("streak_broken_by_unknown")
               else "No current run.")
        stale = False
    else:
        kind = "ready" if ready > 0 else "withheld"
        count = ready if ready > 0 else withheld
        if age > 86400:
            run = (f"Latest run: {count} {kind} in a row "
                   f"(newest cycle {_fmt_age(age)} ago).")
            stale = True
        else:
            run = f"Current run: {count} {kind} in a row."
            stale = False
    detail = ("journal trends (research journal, same aggregation "
              "as the panel and the digest): "
              + "; ".join(window_parts) + ". " + run)
    excluded = trends["excluded"]
    if excluded > 0:
        detail += (f" ({excluded} future-dated or unreadable "
                   "row(s) excluded from trends.)")
    return _line(WARN if stale else PASS, "journal-trends", detail)


def check_data_dir(data_dir):
    data_dir = Path(data_dir)
    if not data_dir.exists():
        return _line(WARN, "data-dir", f"{data_dir} does not exist yet — "
                                       "it is created on first run.")
    if not os.access(data_dir, os.W_OK):
        return _line(FAIL, "data-dir", f"{data_dir} is not writable — the "
                                       "app stores its databases there. "
                                       "Fix the folder permissions or move "
                                       "the installation.")
    return _line(PASS, "data-dir", f"{data_dir} exists and is writable")


def check_port(port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", int(port)))
    except OSError:
        return _line(WARN, "port", f"127.0.0.1:{port} is already in use — "
                                   "the app may already be running; if "
                                   "not, close whatever holds the port "
                                   "before starting.")
    finally:
        sock.close()
    return _line(PASS, "port", f"127.0.0.1:{port} is free")


def _named_files(doc):
    names = set()
    text = doc.read_text(encoding="utf-8")
    for token in re.findall(r"`([^`\n]+)`|\]\(([^)\n]+)\)", text):
        for cand in _FILE_TOKEN.findall(token[0] or token[1]):
            names.add(cand)
    return names


def check_doc_references(root):
    """The Bundle A docs-reference guard, as a runtime check (FE6)."""
    root = Path(root)
    starts = sorted(root.glob("START_HERE_v*.md"))
    docs = ([starts[-1]] if starts else []) + [root / "WINDOWS_MT5_SMOKE.md"]
    basenames = set()
    for base in (root, root.parent / "browser_edition"):
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if path.is_file():
                basenames.add(path.name)
    missing = []
    for doc in docs:
        if not doc.exists():
            continue
        for name in sorted(_named_files(doc)):
            if (root / name).exists() or Path(name).name in basenames \
                    or Path(name).name == "release_info.json":
                continue
            missing.append(f"{doc.name} names {name}")
    if missing:
        return _line(FAIL, "docs", "setup docs reference files that are "
                                   "not in this installation: "
                                   + "; ".join(missing))
    return _line(PASS, "docs", "every file the setup docs name is present")


def check_webhook(env=None):
    """Webhook configuration line (v2.5.149, audit f1).

    Validates the environment-variable form with the same
    _url_problem / parse_event_selection the delivery path uses.
    The URL itself is never printed — host only, exactly like the
    delivery logs — because the path often carries a secret
    token, and an unknown event token is never echoed either (a
    URL pasted into the events variable must not leak). The
    scanner's --webhook-url / --webhook-events flags are
    per-process and invisible here; every line says so rather
    than claiming the feature is off everywhere (v2.5.150 L4,
    extended to the events flag in Bundle D). Read-only: this
    check sends nothing — the test ping is scanner.py
    --webhook-test, deliberately not here."""
    import webhook_alerts
    environ = os.environ if env is None else env
    value = environ.get(webhook_alerts.ENV_VAR, "").strip()
    events_raw = environ.get(webhook_alerts.EVENTS_ENV_VAR, "")
    events_set = bool(str(events_raw).strip())
    events_problem = (webhook_alerts.event_selection_problem(events_raw)
                      if events_set else None)
    enabled = (webhook_alerts.parse_event_selection(events_raw)
               if events_set and events_problem is None
               else frozenset(webhook_alerts.ALL_EVENTS))
    caveat = (" Scanner --webhook-url / --webhook-events flags "
              "override these variables and would not show here.")
    if events_problem is not None:
        events_note = (
            f" ${webhook_alerts.EVENTS_ENV_VAR} is set but "
            f"invalid ({events_problem}); every webhook event "
            "stays off until it is fixed.")
    elif events_set:
        disabled = [name for name in webhook_alerts.ALL_EVENTS
                    if name not in enabled]
        events_note = (
            f" Events enabled via "
            f"${webhook_alerts.EVENTS_ENV_VAR}: "
            f"{webhook_alerts.format_events(enabled)}"
            + (f" (disabled: {', '.join(disabled)})."
               if disabled else " (all events)."))
    else:
        events_note = (
            " Events: setup_admitted, cycle_withheld, "
            "cycle_recovered (all enabled; restrict with "
            f"--webhook-events or "
            f"${webhook_alerts.EVENTS_ENV_VAR}).")
    if not value:
        if events_problem is not None:
            return _line(WARN, "webhook",
                         f"not configured via "
                         f"${webhook_alerts.ENV_VAR} (off by "
                         "default; nothing is sent)." + events_note
                         + caveat)
        return _line(PASS, "webhook",
                     f"not configured via ${webhook_alerts.ENV_VAR} "
                     "(off by default). Nothing is sent."
                     + events_note + caveat)
    problem = webhook_alerts._url_problem(value)
    if problem is not None:
        return _line(WARN, "webhook",
                     f"${webhook_alerts.ENV_VAR} is set but not "
                     f"deliverable ({problem}); webhook alerts stay "
                     "off until it is fixed. The URL is not printed "
                     "here — check it where you set it."
                     + events_note + caveat)
    if events_problem is not None:
        return _line(WARN, "webhook",
                     f"configured via ${webhook_alerts.ENV_VAR} "
                     f"(host: {webhook_alerts._host_only(value)}; "
                     "full URL never printed)." + events_note
                     + caveat)
    return _line(PASS, "webhook",
                 f"configured via ${webhook_alerts.ENV_VAR} "
                 f"(host: {webhook_alerts._host_only(value)}; full "
                 "URL never printed)." + events_note + caveat)


def check_webhook_history(data_dir):
    """Alert-history tail (v2.5.151 Bundle B).

    Reads data/webhook_outcomes.jsonl under --data-dir — the
    dispatch-time outcome record both processes append to — and
    reports the recent outcome counts plus the latest record.
    Read-only: a missing file is the honest fresh-install state
    (PASS, said plainly, never created here), an empty file is
    said as empty, and unreadable lines are counted and WARNed
    without hiding the valid records. Host only, exactly as
    recorded; the file never holds the URL. The by-event
    breakdown is zero-filled over the same event vocabulary as
    the dashboard summary and the digest (v2.5.153 Bundle A,
    audit F1), so a zero for an event — a failed
    cycle_recovered that never happened, say — is an explicit
    zero, never an absence."""
    import webhook_alerts
    path = webhook_alerts.history_path(data_dir)
    summary = webhook_alerts.history_summary(path)
    name = webhook_alerts.HISTORY_FILENAME
    if not summary["exists"]:
        return _line(PASS, "webhook-history",
                     f"no {name} yet — created in the data folder "
                     "at the first webhook dispatch outcome "
                     "(delivered, failed, skipped or suppressed); "
                     "nothing recorded so far is the normal state "
                     "when webhooks are off or unused.")
    counts = summary["by_outcome"]
    by_event = summary.get("by_event") or {}
    event_parts = ", ".join(
        f"{event} {by_event.get(event, 0)}"
        for event in webhook_alerts.EVENT_VOCABULARY)
    detail = (f"{summary['total']} recorded outcomes in {name}: "
              f"{counts['delivered']} delivered, "
              f"{counts['failed']} failed, "
              f"{counts['skipped']} skipped (event disabled), "
              f"{counts['suppressed']} suppressed (throttle); "
              f"by event: {event_parts}; "
              f"by process: {summary['by_process']['scanner']} "
              f"scanner, {summary['by_process']['web']} web.")
    last = summary["last"]
    if last is not None:
        # Defence in depth (v2.5.152 Bundle A, audit L3): the
        # reader already rejects over-length error values, and
        # the doctor truncates what it prints regardless, so a
        # planted identifier-shaped value is never echoed whole.
        error = last["error"] or ""
        cap = webhook_alerts.HISTORY_ERROR_MAX_CHARS
        if len(error) > cap:
            error = error[:cap] + "…"
        detail += (f" Latest: {last['ts_utc'][:19].replace('T', ' ')} "
                   f"UTC {last['event']} outcome={last['outcome']} "
                   f"(host: {last['host']}, {last['process']}"
                   + (f", {error}" if error else "")
                   + ").")
    else:
        detail += " No valid outcome records yet."
    if summary.get("truncated"):
        detail += (" The file is larger than the bounded read "
                   "cap, so the counts above cover its newest "
                   "tail only.")
    if summary["corrupt"]:
        return _line(WARN, "webhook-history",
                     detail + f" {summary['corrupt']} unreadable "
                     "line(s) were skipped — the valid records "
                     "above are unaffected; unreadable lines are "
                     "dropped at the next bounded prune when the "
                     "file is writable. The file was left "
                     "untouched.")
    return _line(PASS, "webhook-history", detail)


def prune_journal(data_dir, retention_days):
    """Opt-in retention prune of both journal stores (v2.5.153 C).

    The ONLY write path in the doctor, and it runs only when
    main() is given --prune-journal-days: the default check run
    stays read-only (see the module docstring). Each store is
    pruned by its own module's rules (database.prune_journal_rows
    for the research journal, TradeLedger.prune_cycles for the
    ledger) — staged, future-dated and unparseable rows survive
    in both. A missing or empty store is skipped, never created.
    Returns (lines, failed): one printed line per store, and
    True when any store's prune failed (nothing was deleted from
    a failed store — the delete runs only after the rows were
    classified, so a mid-prune failure cannot half-delete).
    """
    import database as _database
    from trade_ledger import TradeLedger
    lines = []
    failed = False
    research = Path(data_dir) / "scanner.db"
    if not research.exists() or research.stat().st_size == 0:
        lines.append("prune: research journal: no scanner.db yet, "
                     "nothing pruned")
    else:
        try:
            conn = sqlite3.connect(str(research))
            try:
                conn.row_factory = sqlite3.Row
                report = _database.prune_journal_rows(
                    conn, retention_days)
                conn.commit()
            finally:
                conn.close()
            lines.append("prune: " + _prune_report_line(
                "research", report))
        except Exception as exc:  # noqa: BLE001 -- operator-facing
            failed = True
            # v2.5.173 (audit I7): name the requested retention in
            # the failure line — an out-of-range flag value (e.g.
            # an overflowing --prune-journal-days) failed the
            # prune, not the journal, and the old line blamed the
            # store without ever naming the value.
            lines.append(f"prune: research journal unavailable — "
                         f"{exc} (retention {retention_days}d "
                         f"requested); nothing was deleted from "
                         f"this store")
    ledger = Path(data_dir) / "super_agent.db"
    if not ledger.exists() or ledger.stat().st_size == 0:
        lines.append("prune: ledger journal: no super_agent.db yet, "
                     "nothing pruned")
    else:
        store = None
        try:
            store = TradeLedger(str(ledger))
            report = store.prune_cycles(retention_days)
            lines.append("prune: " + _prune_report_line(
                "ledger", report))
        except Exception as exc:  # noqa: BLE001 -- operator-facing
            failed = True
            # v2.5.173 (audit I7): as the research line above —
            # name the requested retention, not just the store.
            lines.append(f"prune: ledger journal unavailable — "
                         f"{exc} (retention {retention_days}d "
                         f"requested); nothing was deleted from "
                         f"this store")
        finally:
            if store is not None:
                try:
                    store.close()
                except Exception:
                    pass
    return lines, failed


def _prune_report_line(label, report):
    """One store's prune report as a single honest line."""
    return (f"{label} journal: deleted {report['deleted']} cycles "
            f"older than {report['cutoff_utc'][:10]} "
            f"(retention {report['retention_days']}d, requested "
            f"{report['requested_retention_days']}d); "
            f"{report['retained']} retained, "
            f"{report['skipped_staged']} staged skipped, "
            f"{report['skipped_unparseable_or_future']} "
            f"unparseable-or-future skipped")


def run_checks(data_dir=DATA_DIR, port=5000, root=PROJECT_ROOT):
    lines = [check_python()]
    lines += check_dependencies(root)
    lines.append(check_mt5())
    lines += check_databases(data_dir)
    lines.append(check_coverage(data_dir))
    lines.append(check_journal(data_dir))
    lines.append(check_journal_trends(data_dir))
    lines.append(check_data_dir(data_dir))
    lines.append(check_port(port))
    lines.append(check_doc_references(root))
    lines.append(check_webhook())
    lines.append(check_webhook_history(data_dir))
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default=str(DATA_DIR),
                        help="data directory (default: the app data dir)")
    parser.add_argument("--port", type=int, default=5000,
                        help="dashboard port to probe (default: 5000)")
    parser.add_argument("--prune-journal-days", type=int, default=None,
                        nargs="?", const=90, metavar="DAYS",
                        help="opt-in only: after the checks, prune the "
                        "scan-cycle journals in both databases to "
                        "DAYS days (default 90 when no number is "
                        "given, floored at the 30-day served window); "
                        "staged, future-dated and unparseable rows "
                        "are never deleted. Without this flag the "
                        "doctor deletes nothing")
    args = parser.parse_args(argv)
    if (args.prune_journal_days is not None
            and args.prune_journal_days < 1):
        parser.error("--prune-journal-days must be at least 1")
    # v2.5.173 (audit L2): check_port binds 127.0.0.1:<port> and
    # catches only OSError (the in-use shape -> WARN), so an
    # out-of-range port raised a raw OverflowError from bind()
    # after the other 17 checks had already printed. Validate the
    # range at the boundary — the value is invalid before any
    # check runs — with the same exit-2 shape as --port abc.
    if not 0 <= args.port <= 65535:
        parser.error(f"--port must be between 0 and 65535, "
                     f"got {args.port}")
    lines = run_checks(data_dir=args.data_dir, port=args.port)
    for entry in lines:
        print(f"[{entry['status']}] {entry['check']}: {entry['detail']}")
    failed = sum(1 for e in lines if e["status"] == FAIL)
    warned = sum(1 for e in lines if e["status"] == WARN)
    print(f"doctor: {len(lines)} checks, {failed} failed, {warned} "
          f"warnings — " + ("environment looks ready."
                            if not failed else
                            "fix the FAIL lines above before first run."))
    if args.prune_journal_days is not None:
        prune_lines, prune_failed = prune_journal(
            args.data_dir, args.prune_journal_days)
        for line in prune_lines:
            print(line)
        return 1 if (failed or prune_failed) else 0
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
