"""First-run self-check (v2.5.142, FE6): python doctor_cli.py.

Bundle A (v2.5.141) made every startup *failure* honest, one problem
at a time, at the moment it happened. This is the pre-flight version:
one command that checks the whole list up front — Python, the pinned
dependencies, MetaTrader5, both databases, the data directory, the
dashboard port, and the files the setup docs name — and prints a
PASS / WARN / FAIL line for each with the same actionable wording the
startup paths use.

Read-only by design, and by test: databases are opened through a
read-only SQLite URI and only PRAGMA/SELECT reads are issued, so
the check itself can never migrate, repair or mutate them (the
v2.5.141 F3 lesson applied to the checker). No network access, no
MetaTrader5 connection attempt (import check only), no execution
surface.

    python doctor_cli.py [--data-dir DIR] [--port N]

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


def _probe_database(path, supported_version, label, missing_advice,
                    corrupt_advice):
    """Read-only open + PRAGMA reads. Never creates, migrates or writes."""
    path = Path(path)
    if not path.exists() or path.stat().st_size == 0:
        return _line(WARN, label, f"not present yet ({path.name}) — "
                                  f"{missing_advice}")
    uri = f"file:{path.as_posix()}?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True)
        try:
            quick = conn.execute("PRAGMA quick_check").fetchone()[0]
            version = int(conn.execute("PRAGMA user_version").fetchone()[0])
        finally:
            conn.close()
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
    return str(int(number)) if number == int(number) \
        else f"{number:g}"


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
    if not path.exists() or path.stat().st_size == 0:
        return _line(PASS, "coverage",
                     head + "observed extremes unavailable — no "
                     "research database yet (scanner.db), so no "
                     "coverage records to judge them against.")
    uri = f"file:{path.as_posix()}?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True)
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
            observed = (f"observed over {records} coverage "
                        f"records: largest in-window gap "
                        f"{_fmt_number(row[1] or 0)}s, fewest "
                        f"samples in a window "
                        f"{_fmt_number(row[2] or 0)}.")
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


def run_checks(data_dir=DATA_DIR, port=5000, root=PROJECT_ROOT):
    lines = [check_python()]
    lines += check_dependencies(root)
    lines.append(check_mt5())
    lines += check_databases(data_dir)
    lines.append(check_coverage(data_dir))
    lines.append(check_data_dir(data_dir))
    lines.append(check_port(port))
    lines.append(check_doc_references(root))
    lines.append(check_webhook())
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default=str(DATA_DIR),
                        help="data directory (default: the app data dir)")
    parser.add_argument("--port", type=int, default=5000,
                        help="dashboard port to probe (default: 5000)")
    args = parser.parse_args(argv)
    lines = run_checks(data_dir=args.data_dir, port=args.port)
    for entry in lines:
        print(f"[{entry['status']}] {entry['check']}: {entry['detail']}")
    failed = sum(1 for e in lines if e["status"] == FAIL)
    warned = sum(1 for e in lines if e["status"] == WARN)
    print(f"doctor: {len(lines)} checks, {failed} failed, {warned} "
          f"warnings — " + ("environment looks ready."
                            if not failed else
                            "fix the FAIL lines above before first run."))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
