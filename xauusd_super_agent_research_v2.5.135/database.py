"""
database.py — SQLite + JSON storage for XAUUSD Scanner.
Stores: all signals, best setups, price ticks.
Resolves setup outcomes via MT5 bars or live tick tracking.
Auto-exports JSON to data/ folder every hour.
"""

import math
import stat
from sqlite_backup import publish_sqlite_backup
from sqlite_resources import cleanup_sqlite_connection, managed_sqlite_connection
import numpy as np
from contextlib import contextmanager
from numbers import Integral
from runtime_identity import require_fresh_tick
from research_geometry import midpoint
from ledger_identity import utc_stamp, stamp_text, stored_stamp
import os
import uuid
import sqlite3, json, time, threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from app_paths import DATA_DIR, atomic_write_json
from operational_log import warn_rate_limited

from build_info import VERSION
from research_snapshot import (FORMAT, FORMAT_VERSION, ResearchExportError,
                               valid_uuid, seal_snapshot, validate_snapshot, read_snapshot_file)

def _warn_optional_publication(key, message, *, error=None):
    """Optional publication diagnostics must not invalidate completed output.

    Only ordinary logging errors are best-effort. Interrupts/exits still
    propagate, and mandatory publication/backup errors are not routed here.
    """
    if error is not None:
        try:
            detail = str(error)
        except Exception:
            detail = '<error text unavailable>'
        message += detail
    try:
        warn_rate_limited(key, message)
    except Exception:
        pass
    return message


DATA_DIR.mkdir(exist_ok=True)
DB_PATH  = DATA_DIR / "scanner.db"
_lock    = threading.Lock()
SCHEMA_VERSION = 7
DEFAULT_BACKUP_RETENTION = 10

SCHEMA = """
CREATE TABLE IF NOT EXISTS setups (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    fired_at        TEXT NOT NULL, fired_ts REAL NOT NULL,
    name            TEXT NOT NULL, pattern_type TEXT NOT NULL DEFAULT '',
    direction       TEXT NOT NULL, timeframe TEXT NOT NULL,
    entry           REAL NOT NULL, stop_loss REAL NOT NULL,
    take_profit     REAL NOT NULL, rr REAL NOT NULL DEFAULT 0,
    confidence      REAL NOT NULL, grade TEXT NOT NULL DEFAULT 'C',
    confluence_score INTEGER NOT NULL DEFAULT 0,
    confluence_cats TEXT NOT NULL DEFAULT '[]',
    session_name    TEXT NOT NULL DEFAULT '',
    session_status TEXT NOT NULL DEFAULT 'unknown',
    session_decision_utc TEXT NOT NULL DEFAULT '',
    scoring_policy TEXT NOT NULL DEFAULT 'unknown',
    notes           TEXT NOT NULL DEFAULT '',
    outcome         TEXT NOT NULL DEFAULT 'pending',
    exit_price      REAL NOT NULL DEFAULT 0,
    exit_ts         TEXT NOT NULL DEFAULT '',
    pnl_r           REAL NOT NULL DEFAULT 0,
    bars_to_exit    INTEGER NOT NULL DEFAULT 0,
    max_favorable   REAL NOT NULL DEFAULT 0,
    max_adverse     REAL NOT NULL DEFAULT 0,
    resolution_method TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS all_signals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fired_at TEXT NOT NULL, fired_ts REAL NOT NULL,
    name TEXT NOT NULL, pattern_type TEXT NOT NULL DEFAULT '',
    direction TEXT NOT NULL, timeframe TEXT NOT NULL,
    entry REAL NOT NULL, stop_loss REAL NOT NULL,
    take_profit REAL NOT NULL, rr REAL NOT NULL DEFAULT 0,
    confidence REAL NOT NULL, signal TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS price_ticks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL, price REAL NOT NULL,
    bid REAL NOT NULL DEFAULT 0, ask REAL NOT NULL DEFAULT 0,
    received_ts REAL NOT NULL DEFAULT 0,
    observed_utc TEXT NOT NULL DEFAULT '',
    time_basis TEXT NOT NULL DEFAULT 'legacy_receipt'
);
CREATE TABLE IF NOT EXISTS setup_coverage (
    setup_id INTEGER PRIMARY KEY,
    coverage_version INTEGER NOT NULL DEFAULT 1,
    state TEXT NOT NULL DEFAULT 'unknown',
    first_quote_utc TEXT NOT NULL DEFAULT '',
    last_quote_utc TEXT NOT NULL DEFAULT '',
    sample_count INTEGER NOT NULL DEFAULT 0,
    max_gap_seconds REAL NOT NULL DEFAULT 0,
    interruptions INTEGER NOT NULL DEFAULT 0,
    window_complete INTEGER NOT NULL DEFAULT 0,
    threshold_seconds REAL NOT NULL DEFAULT 0,
    updated_utc TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS scan_cycles (
    cycle_id TEXT PRIMARY KEY,
    state TEXT NOT NULL DEFAULT 'staged',
    scan_count INTEGER NOT NULL DEFAULT 0,
    started_utc TEXT NOT NULL DEFAULT '',
    committed_utc TEXT NOT NULL DEFAULT '',
    owner TEXT NOT NULL DEFAULT '',
    heartbeat_utc TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_setups_fired   ON setups(fired_ts);
CREATE INDEX IF NOT EXISTS idx_setups_outcome ON setups(outcome);
CREATE INDEX IF NOT EXISTS idx_signals_fired  ON all_signals(fired_ts);
CREATE INDEX IF NOT EXISTS idx_ticks_ts       ON price_ticks(ts);
"""

def _raw_conn():
    conn = sqlite3.connect(str(DB_PATH), timeout=10.0)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=10000")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn
    except BaseException as primary:
        cleanup_sqlite_connection(conn, primary=primary)
        raise


class ResearchProfileError(RuntimeError):
    """Live research scope is absent, invalid, or different from this database."""


# Per-process verification is deliberately not inherited after fork. Persistent
# metadata identifies a dataset, not broker authentication or row provenance.
_verified_profiles = {}
_live_required = set()


def _profile_key():
    return (os.getpid(), os.path.normcase(str(Path(DB_PATH).resolve())))


def require_research_binding():
    with _lock:
        key = _profile_key()
        _live_required.add(key)
        _verified_profiles.pop(key, None)


def suspend_research_binding():
    require_research_binding()


def _stored_profile(conn):
    rows = conn.execute("SELECT * FROM research_profile").fetchall()
    if not rows:
        return None
    if len(rows) != 1 or rows[0]['id'] != 1:
        raise ResearchProfileError("Malformed research ownership metadata")
    row = dict(rows[0])
    from runtime_identity import validate_identity_digest
    try:
        validate_identity_digest(row['account_identity_sha256'])
        if not isinstance(row['symbol'], str) or not row['symbol'].strip() or row['symbol'] != row['symbol'].strip():
            raise ValueError("Invalid symbol")
        if len(row['dataset_id']) != 32 or uuid.UUID(hex=row['dataset_id']).hex != row['dataset_id']:
            raise ValueError("Invalid dataset identifier")
        stored_stamp(row['bound_utc'], 'research binding timestamp')
        if row['legacy_adoption'] not in (0, 1):
            raise ValueError("Invalid adoption flag")
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise ResearchProfileError("Invalid research ownership metadata") from exc
    return row



def _export_state(conn):
    rows=conn.execute('SELECT * FROM research_export_state').fetchall()
    if len(rows) != 1 or rows[0]['id'] != 1:
        raise ResearchProfileError('Invalid research export state')
    state=dict(rows[0])
    if not valid_uuid(state['history_id']) or any(type(state[k]) is not int or state[k] < 0 for k in ('revision','clear_epoch')) or state['clear_epoch'] > state['revision']:
        raise ResearchProfileError('Invalid research export identity or counters')
    return state

def _guard_profile(conn):
    _binding_state(conn)
    key = _profile_key()
    owner = _stored_profile(conn)
    expected = _verified_profiles.get(key)
    if owner is None and expected is None and key not in _live_required:
        return {'status': 'OFFLINE_UNBOUND', 'legacy_adoption': False}
    if owner is None or expected is None or owner != expected:
        raise ResearchProfileError("Research database is not verified for this account/symbol. "
            "Use an isolated data directory; unknown legacy history requires explicit backed-up adoption.")
    return {**owner, 'status': 'VERIFIED_CURRENT_PROCESS',
            'legacy_adoption': bool(owner['legacy_adoption'])}


def get_conn():
    """Guarded library connection; direct SQLite access remains privileged."""
    conn = _raw_conn()
    try:
        _guard_profile(conn)
        return conn
    except BaseException as primary:
        cleanup_sqlite_connection(conn, primary=primary)
        raise


def _binding_state(conn):
    """Refuse unsupported/known-incompatible metadata for binding and access.

    Repeated after BEGIN IMMEDIATE: preflight is not a writer reservation.
    This is a known-schema/state guard, not file provenance authentication.
    """
    try:
        current = int(conn.execute('PRAGMA user_version').fetchone()[0])
        if current != SCHEMA_VERSION:
            raise ResearchProfileError('Research binding requires the initialized supported schema version')
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        required = {'setups', 'all_signals', 'price_ticks', 'research_profile', 'research_export_state'}
        if not required <= tables or tables & {'trades', 'candles', 'runtime_profile'}:
            raise ResearchProfileError('Research binding requires a compatible web research database')
        return _export_state(conn)
    except (sqlite3.DatabaseError, KeyError, IndexError, TypeError, ValueError) as error:
        raise ResearchProfileError('Invalid research binding schema or export metadata') from error


def bind_research_profile(account_identity_sha256, symbol, *, allow_legacy=False):
    from runtime_identity import validate_identity_digest
    # Fail closed even for malformed requests; no fallback to unbound mode.
    require_research_binding()
    validate_identity_digest(account_identity_sha256)
    if not isinstance(symbol, str) or not symbol.strip() or symbol != symbol.strip():
        raise ValueError("Research symbol must be exact non-empty text")
    if type(allow_legacy) is not bool:
        raise ValueError("Legacy adoption must be boolean")
    with _lock:
        key = _profile_key()
        backup = None
        try:
            with managed_sqlite_connection(_raw_conn(), rollback_on_error=True) as conn:
                _binding_state(conn)
                conn.execute('BEGIN IMMEDIATE')
                _binding_state(conn)
                owner = _stored_profile(conn)
                if owner is not None:
                    if owner['account_identity_sha256'] != account_identity_sha256 or owner['symbol'] != symbol:
                        raise ResearchProfileError("Research database belongs to a different account/symbol; use an isolated data directory")
                else:
                    legacy = any(conn.execute(f'SELECT 1 FROM {table} LIMIT 1').fetchone()
                                 for table in ('setups', 'all_signals', 'price_ticks'))
                    if legacy and not allow_legacy:
                        raise ResearchProfileError("Unknown legacy research history. Review it before using --adopt-legacy-research-profile; no ownership was assigned")
                    if legacy:
                        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
                        backup = Path(DB_PATH).with_name(f'scanner_pre_profile_bind_{stamp}_{uuid.uuid4().hex}.db')
                        # The writer reservation freezes the pre-adoption snapshot.
                        # This backup is never part of automatic retention pruning.
                        with managed_sqlite_connection(_raw_conn()) as source:
                            backup = publish_sqlite_backup(source, backup)
                    owner = {'id': 1, 'account_identity_sha256': account_identity_sha256,
                             'symbol': symbol, 'dataset_id': uuid.uuid4().hex,
                             'bound_utc': datetime.now(timezone.utc).isoformat(),
                             'legacy_adoption': int(legacy)}
                    conn.execute('INSERT INTO research_profile VALUES (?,?,?,?,?,?)', tuple(owner.values()))
                conn.commit()
            # Verification is usable only after the entire owned scope succeeds,
            # including close. A late error may have persisted the owner: a fresh
            # explicit bind can validate/reuse it, never assume rollback/reassign.
            _verified_profiles[key] = dict(owner)
            return {**owner, 'legacy_adoption': bool(owner['legacy_adoption']),
                    'backup_path': str(backup) if backup else None}
        except BaseException:
            _verified_profiles.pop(key, None)
            raise


@contextmanager
def _read_connection():
    with _lock:
        with managed_sqlite_connection(_raw_conn(), rollback_on_exit=True) as conn:
            conn.execute('BEGIN')
            _guard_profile(conn)
            yield conn


def init_db():
    with _lock:
        _verified_profiles.pop(_profile_key(), None)
        existed_before_open = Path(DB_PATH).exists() and Path(DB_PATH).stat().st_size > 0
        with managed_sqlite_connection(_raw_conn(), rollback_on_error=True) as conn:
            current = int(conn.execute("PRAGMA user_version").fetchone()[0])
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if tables & {'trades', 'candles', 'runtime_profile'} or (current >= 3 and not {'setups', 'all_signals', 'price_ticks', 'research_profile'} <= tables) or (current == SCHEMA_VERSION and 'research_export_state' not in tables):
                raise RuntimeError("Not a compatible web research database")
            if current == SCHEMA_VERSION:
                _export_state(conn)
                _stored_profile(conn)
            if current > SCHEMA_VERSION:
                raise RuntimeError(f"Database schema {current} is newer than supported {SCHEMA_VERSION}")
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("BEGIN IMMEDIATE")
            current = int(conn.execute("PRAGMA user_version").fetchone()[0])
            if current > SCHEMA_VERSION:
                raise RuntimeError("Database version changed during initialization")
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
            if tables & {'trades', 'candles', 'runtime_profile'}:
                raise RuntimeError("Not a compatible web research database")
            if current < SCHEMA_VERSION and (existed_before_open or current > 0 or tables):
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                target = Path(DB_PATH).with_name(f"{Path(DB_PATH).stem}_pre_migration_v{current}_{stamp}_{uuid.uuid4().hex}.db")
                with managed_sqlite_connection(_raw_conn()) as source:
                    publish_sqlite_backup(source, target)
            for statement in SCHEMA.split(';'):
                if statement.strip():
                    conn.execute(statement)
            setup_columns = {row["name"] for row in conn.execute("PRAGMA table_info(setups)")}
            for name, kind in {"session_status":"TEXT NOT NULL DEFAULT 'unknown'", "session_decision_utc":"TEXT NOT NULL DEFAULT ''", "scoring_policy":"TEXT NOT NULL DEFAULT 'unknown'"}.items():
                if name not in setup_columns: conn.execute(f'ALTER TABLE setups ADD COLUMN "{name}" {kind}')
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(price_ticks)")}
            additions = {"received_ts": "REAL NOT NULL DEFAULT 0",
                         "observed_utc": "TEXT NOT NULL DEFAULT ''",
                         "time_basis": "TEXT NOT NULL DEFAULT 'legacy_receipt'"}
            for name, kind in additions.items():
                if name not in columns:
                    conn.execute(f'ALTER TABLE price_ticks ADD COLUMN "{name}" {kind}')
            # v2.5.138 (T3): cycle-journal ownership/lease columns.
            cycle_columns = {row["name"] for row in conn.execute("PRAGMA table_info(scan_cycles)")}
            for name, kind in {"owner": "TEXT NOT NULL DEFAULT ''",
                               "heartbeat_utc": "TEXT NOT NULL DEFAULT ''"}.items():
                if name not in cycle_columns:
                    conn.execute(f'ALTER TABLE scan_cycles ADD COLUMN "{name}" {kind}')
            conn.execute("""CREATE UNIQUE INDEX IF NOT EXISTS idx_ticks_broker_observed
                ON price_ticks(observed_utc) WHERE time_basis='broker_observed'""")
            conn.execute("""CREATE TABLE IF NOT EXISTS research_profile (
                id INTEGER PRIMARY KEY CHECK(id=1), account_identity_sha256 TEXT NOT NULL,
                symbol TEXT NOT NULL, dataset_id TEXT NOT NULL, bound_utc TEXT NOT NULL,
                legacy_adoption INTEGER NOT NULL CHECK(legacy_adoption IN (0,1)))""")
            for action in ('UPDATE', 'DELETE'):
                conn.execute(f"""CREATE TRIGGER IF NOT EXISTS immutable_research_profile_{action.lower()}
                    BEFORE {action} ON research_profile BEGIN
                    SELECT RAISE(ABORT, 'research profile is immutable'); END""")
            conn.execute("""CREATE TRIGGER IF NOT EXISTS immutable_research_profile_insert
                BEFORE INSERT ON research_profile WHEN EXISTS (SELECT 1 FROM research_profile)
                BEGIN SELECT RAISE(ABORT, 'research profile is immutable'); END""")
            conn.execute("""CREATE TABLE IF NOT EXISTS research_export_state (
                id INTEGER PRIMARY KEY CHECK(id=1), history_id TEXT NOT NULL,
                revision INTEGER NOT NULL CHECK(typeof(revision)='integer' AND revision>=0),
                clear_epoch INTEGER NOT NULL CHECK(typeof(clear_epoch)='integer' AND clear_epoch>=0 AND clear_epoch<=revision))""")
            if conn.execute('SELECT 1 FROM research_export_state').fetchone() is None:
                conn.execute('INSERT INTO research_export_state VALUES(1,?,0,0)', (uuid.uuid4().hex,))
            conn.execute("""CREATE TRIGGER IF NOT EXISTS immutable_export_history
                BEFORE UPDATE ON research_export_state
                WHEN NEW.history_id!=OLD.history_id OR NEW.id!=OLD.id OR NEW.revision<OLD.revision OR NEW.clear_epoch<OLD.clear_epoch
                BEGIN SELECT RAISE(ABORT, 'export history identity/counters cannot regress'); END""")
            conn.execute("""CREATE TRIGGER IF NOT EXISTS immutable_export_state_delete
                BEFORE DELETE ON research_export_state
                BEGIN SELECT RAISE(ABORT, 'export state cannot be deleted'); END""")
            conn.execute("""CREATE TRIGGER IF NOT EXISTS immutable_export_state_insert
                BEFORE INSERT ON research_export_state WHEN EXISTS (SELECT 1 FROM research_export_state)
                BEGIN SELECT RAISE(ABORT, 'export history state already exists'); END""")
            for table in ('setups','all_signals','price_ticks'):
                for action in ('INSERT','UPDATE','DELETE'):
                    conn.execute(f"""CREATE TRIGGER IF NOT EXISTS revision_{table}_{action.lower()}
                        AFTER {action} ON {table} BEGIN
                        UPDATE research_export_state SET revision=revision+1 WHERE id=1; END""")
            # v2.5.139 (T2): analytics-scoped revision. The analytics
            # computation consumes ONLY the setups table (every
            # statistic), setup_coverage (the coverage summary), the
            # research profile and the export history identity — proven
            # by reading _analytics_from_trades / coverage_summary /
            # get_backtest_analytics. This counter is bumped by triggers
            # on exactly those two mutable input tables, so the
            # per-cycle tick and signal writes (price_ticks /
            # all_signals) no longer invalidate the analytics cache.
            conn.execute("""CREATE TABLE IF NOT EXISTS analytics_state (
                id INTEGER PRIMARY KEY CHECK(id=1),
                revision INTEGER NOT NULL CHECK(typeof(revision)='integer' AND revision>=0))""")
            if conn.execute('SELECT 1 FROM analytics_state').fetchone() is None:
                conn.execute('INSERT INTO analytics_state VALUES(1,0)')
            conn.execute("""CREATE TRIGGER IF NOT EXISTS immutable_analytics_state_delete
                BEFORE DELETE ON analytics_state
                BEGIN SELECT RAISE(ABORT, 'analytics state cannot be deleted'); END""")
            conn.execute("""CREATE TRIGGER IF NOT EXISTS immutable_analytics_state_insert
                BEFORE INSERT ON analytics_state WHEN EXISTS (SELECT 1 FROM analytics_state)
                BEGIN SELECT RAISE(ABORT, 'analytics state already exists'); END""")
            for table in ('setups','setup_coverage'):
                for action in ('INSERT','UPDATE','DELETE'):
                    conn.execute(f"""CREATE TRIGGER IF NOT EXISTS analytics_revision_{table}_{action.lower()}
                        AFTER {action} ON {table} BEGIN
                        UPDATE analytics_state SET revision=revision+1 WHERE id=1; END""")
            _stored_profile(conn)
            _export_state(conn)
            conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            conn.commit()
    print(f"[DB] Ready → {DB_PATH}")


@contextmanager
def _write_connection():
    with _lock:
        with managed_sqlite_connection(get_conn(), rollback_on_error=True) as conn:
            conn.execute("BEGIN IMMEDIATE")
            _guard_profile(conn)
            yield conn
            conn.commit()


def _finite_number(value, field):
    # Configuration/text adapters remain supported, but complex/container/
    # temporal values must not become durable real-valued financial evidence.
    from research_statistics import finite_number
    return finite_number(value, field)


def _validated_setup(s):
    if not isinstance(s, dict):
        raise ValueError("Setup must be a dictionary")
    required = ("name", "direction", "timeframe", "entry", "sl", "tp",
                "rr", "confidence")
    missing = [field for field in required if field not in s]
    if missing:
        raise ValueError(f"Missing setup fields: {', '.join(missing)}")
    if not isinstance(s["name"], str) or not s["name"].strip():
        raise ValueError("Setup name must be non-empty text")
    from signal_lifecycle import TIMEFRAME_SECONDS
    if s["timeframe"] not in TIMEFRAME_SECONDS:
        raise ValueError("Unsupported setup timeframe")
    direction = str(s["direction"]).upper()
    if direction not in {"BUY", "SELL"}:
        raise ValueError("direction must be BUY or SELL")
    entry = _finite_number(s["entry"], "entry")
    sl = _finite_number(s["sl"], "sl")
    tp = _finite_number(s["tp"], "tp")
    rr = _finite_number(s["rr"], "rr")
    confidence = _finite_number(s["confidence"], "confidence")
    if min(entry, sl, tp) <= 0:
        raise ValueError("entry, sl, and tp must be positive")
    if direction == "BUY" and not sl < entry < tp:
        raise ValueError("BUY setup must satisfy sl < entry < tp")
    if direction == "SELL" and not tp < entry < sl:
        raise ValueError("SELL setup must satisfy tp < entry < sl")
    if rr <= 0 or not 0 <= confidence <= 100:
        raise ValueError("rr must be positive and confidence must be 0..100")
    derived_rr = _finite_number(abs(tp-entry)/abs(entry-sl), "derived rr")
    formats = (derived_rr, round(derived_rr, 1), round(derived_rr, 2))
    if not any(math.isclose(rr, value, rel_tol=1e-9, abs_tol=1e-9) for value in formats):
        raise ValueError("Reported rr contradicts setup geometry")
    return direction, entry, sl, tp, derived_rr, confidence


def save_setup(s: dict, *, dedup_window=None) -> int | None:
    direction, entry, sl, tp, rr, confidence = _validated_setup(s)
    status=s.get("session_status", "unknown")
    policy=s.get("scoring_policy", "unknown")
    name=s.get("session_name", "")
    session_time=s.get("session_decision_utc", "")
    if status not in ("unknown", "unavailable", "available") or not isinstance(policy,str) or not policy or len(policy)>100:
        raise ValueError("Invalid stored research metadata")
    if not isinstance(name,str) or not isinstance(session_time,str):raise ValueError("Invalid session metadata")
    if status=="unavailable" and (name or session_time):raise ValueError("Unavailable session cannot carry a label or decision time")
    if status=="available":
        from session_context import validated_session_metadata
        evidence={'type':'SESSION','direction':'NEUTRAL','timeframe':s.get('timeframe'),'name':name,'decision_time_utc':session_time}
        if validated_session_metadata([evidence],s.get('timeframe'),datetime.now(timezone.utc))['status']!='available':
            raise ValueError("Stored session metadata failed validation")
    window = None if dedup_window is None else _finite_number(dedup_window, "dedup window")
    if window is not None and window <= 0:
        raise ValueError("dedup window must be positive")
    with _write_connection() as conn:
        now = datetime.now(timezone.utc)
        if window is not None and conn.execute("""SELECT 1 FROM setups
            WHERE name=? AND direction=? AND timeframe=? AND ABS(entry-?)<5
              AND fired_ts>? LIMIT 1""",
            (s["name"], direction, s["timeframe"], entry, now.timestamp()-window)).fetchone():
            return None
        cur = conn.execute("""INSERT INTO setups
            (fired_at,fired_ts,name,pattern_type,direction,timeframe,entry,stop_loss,
             take_profit,rr,confidence,grade,confluence_score,confluence_cats,session_name,session_status,session_decision_utc,scoring_policy,notes)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (now.isoformat(), now.timestamp(), s["name"], s.get("pattern_type", ""),
             direction, s["timeframe"], entry, sl, tp, rr, confidence, s.get("grade", "C"),
             s.get("confluence_score", 0), json.dumps(s.get("confluence_cats", []), allow_nan=False),
             s.get("session_name", ""), s.get("session_status", "unknown"),
             s.get("session_decision_utc", ""), s.get("scoring_policy", "unknown"), str(s.get("notes", ""))[:200]))
        return cur.lastrowid


def save_all_signal(sig: dict):
    if not isinstance(sig, dict):
        raise ValueError("Signal must be a dictionary")
    side = {"BULLISH": "BUY", "BEARISH": "SELL"}.get(sig.get("direction"))
    if side is None or sig.get("signal") != side:
        raise ValueError("Signal direction and executable side must agree")
    direction, entry, sl, tp, rr, confidence = _validated_setup({**sig, "direction": side})
    with _write_connection() as conn:
        now = datetime.now(timezone.utc)
        ex = conn.execute("""SELECT id FROM all_signals
            WHERE name=? AND direction=? AND timeframe=? AND fired_ts>? LIMIT 1""",
            (sig["name"], sig["direction"], sig["timeframe"], now.timestamp()-900)).fetchone()
        if ex:
            return None
        cur = conn.execute("""INSERT INTO all_signals
            (fired_at,fired_ts,name,pattern_type,direction,timeframe,entry,stop_loss,
             take_profit,rr,confidence,signal,notes) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (now.isoformat(), now.timestamp(), sig["name"], sig.get("type", ""),
             sig["direction"], sig["timeframe"], entry, sl, tp, rr, confidence,
             side, str(sig.get("notes", ""))[:200]))
        return cur.lastrowid


def setup_already_fired(name, direction, tf, entry, window=900):
    entry = _finite_number(entry, "entry")
    window = _finite_number(window, "window")
    if entry <= 0 or window <= 0:
        raise ValueError("entry/window must be positive")
    with _read_connection() as conn:
        row = conn.execute("""SELECT id FROM setups WHERE name=? AND direction=?
            AND timeframe=? AND ABS(entry-?)<5 AND fired_ts>? LIMIT 1""",
            (name, direction, tf, entry, time.time()-window)).fetchone()
    return row is not None


def save_tick(price, bid=0, ask=0, *, observed_at=None):
    price = _finite_number(price, "price")
    bid, ask = _finite_number(bid, "bid"), _finite_number(ask, "ask")
    if price <= 0 or bid < 0 or ask < 0 or (bid > 0 and ask > 0 and ask < bid):
        raise ValueError("Tick prices must be positive/uncrossed (zero sides only for receipt history)")
    stamp = None if observed_at is None else utc_stamp(observed_at, "broker tick timestamp")
    if stamp is not None:
        require_fresh_tick({"time": stamp})
        if min(bid, ask) <= 0 or not bid <= price <= ask or not math.isclose(price, midpoint(bid, ask), rel_tol=1e-12, abs_tol=0.0):
            raise ValueError("Broker tick requires valid bid/ask and matching midpoint")
    with _write_connection() as conn:
        received = time.time()
        if stamp is not None:
            require_fresh_tick({"time": stamp})
            observed = stamp_text(stamp)
            old = conn.execute("SELECT price,bid,ask FROM price_ticks WHERE observed_utc=? AND time_basis='broker_observed'", (observed,)).fetchone()
            if old:
                if (old["price"], old["bid"], old["ask"]) != (price, bid, ask):
                    raise ValueError("Conflicting broker quote at the same observation time")
                return None
            tick_ts, basis = stamp.timestamp(), 'broker_observed'
        else:
            observed, tick_ts, basis = '', received, 'receipt_time_only'
        cur = conn.execute("""INSERT INTO price_ticks(ts,price,bid,ask,received_ts,observed_utc,time_basis)
            VALUES (?,?,?,?,?,?,?)""", (tick_ts, price, bid, ask, received, observed, basis))
        conn.execute("DELETE FROM price_ticks WHERE ts < ?", (received-86400,))
        return cur.lastrowid


def get_pending_setups():
    with _read_connection() as conn:
        rows = conn.execute("SELECT * FROM setups WHERE outcome='pending' ORDER BY fired_ts,id").fetchall()
    return [dict(r) for r in rows]


def resolve_setup(sid, outcome, exit_price, pnl_r, bars=0, max_fav=0, max_adv=0,
                  method="manual", *, observed_at=None):
    if isinstance(sid, (bool, np.bool_)) or not isinstance(sid, Integral) or sid <= 0:
        raise ValueError("Setup ID must be a positive integer")
    if outcome not in {"win", "loss", "expired", "error"}:
        raise ValueError("Unsupported terminal outcome")
    exit_price = _finite_number(exit_price, "exit price")
    pnl_r = _finite_number(pnl_r, "pnl_r")
    max_fav, max_adv = _finite_number(max_fav, "maximum favorable"), _finite_number(max_adv, "maximum adverse")
    if min(exit_price, max_fav, max_adv) < 0 or (outcome in {'win','loss'} and exit_price <= 0):
        raise ValueError("Exit/excursion values invalid")
    if isinstance(bars, (bool, np.bool_)) or not isinstance(bars, Integral) or bars < 0:
        raise ValueError("Observation count must be a nonnegative integer")
    if not isinstance(method, str) or not method.strip():
        raise ValueError("Resolution method must be non-empty text")
    if (outcome=='win' and pnl_r<=0) or (outcome=='loss' and pnl_r>=0) or (outcome in {'expired','error'} and (pnl_r!=0 or exit_price!=0)):
        raise ValueError("Outcome contradicts exit/P&L")
    stamp = datetime.now(timezone.utc) if observed_at is None else utc_stamp(observed_at, "resolution timestamp")
    with _write_connection() as conn:
        row = conn.execute("SELECT * FROM setups WHERE id=?", (int(sid),)).fetchone()
        if row is None or row["outcome"] != 'pending':
            return False
        if stamp.timestamp() > time.time()+1:
            raise ValueError("Resolution timestamp is in the future")
        if outcome != 'error':
            fired = _finite_number(row['fired_ts'], 'stored firing time')
            if fired <= 0 or stamp.timestamp() < fired or stamp.timestamp() > time.time()+1:
                raise ValueError("Resolution observation is outside valid chronology")
        if outcome in {'win','loss'}:
            direction = row['direction'];entry,sl,tp = (_finite_number(row[k], k) for k in ('entry','stop_loss','take_profit'))
            if direction not in {'BUY','SELL'} or not (0 < sl < entry < tp if direction=='BUY' else 0 < tp < entry < sl):
                raise ValueError("Stored setup geometry is invalid")
            expected = (exit_price-entry)/abs(entry-sl) * (1 if direction=='BUY' else -1)
            boundary = (exit_price>=tp if direction=='BUY' else exit_price<=tp) if outcome=='win' else (exit_price<=sl if direction=='BUY' else exit_price>=sl)
            if not boundary or not math.isfinite(expected) or not math.isclose(pnl_r, expected, rel_tol=1e-9, abs_tol=1e-9):
                raise ValueError("Resolution contradicts stored geometry/return")
            distance = (exit_price-entry) * (1 if direction=='BUY' else -1)
            max_fav = max(max_fav, distance, 0.0)
            max_adv = max(max_adv, -distance, 0.0)
        cur = conn.execute("""UPDATE setups SET outcome=?,exit_price=?,exit_ts=?,pnl_r=?,
            bars_to_exit=?,max_favorable=?,max_adverse=?,resolution_method=? WHERE id=? AND outcome='pending'""",
            (outcome, exit_price, stamp.isoformat(), pnl_r, int(bars), max_fav, max_adv, method, int(sid)))
        return cur.rowcount == 1


def get_ticks_since(ts, *, end_ts=None, broker_only=False):
    ts = _finite_number(ts, "tick lower bound")
    end = time.time() if end_ts is None else _finite_number(end_ts, "tick upper bound")
    with _read_connection() as conn:
        rows = conn.execute("""SELECT id,ts,price,bid,ask,received_ts,observed_utc,time_basis
            FROM price_ticks WHERE ts>? AND ts<=?""" +
            (" AND time_basis='broker_observed'" if broker_only else "") + " ORDER BY ts,id", (ts,end)).fetchall()
    return [dict(r) for r in rows]


def resolve_pending_via_ticks(feed=None):
    """Sampled bid/ask boundary observations, not fills or complete tick replay.

    MT5 bid OHLC cannot prove SELL ask exits or boundary ordering. Do not use
    bars or receipt-time/mid-only legacy rows to invent executable outcomes.

    v2.5.138 (T2): the broker tick window is fetched ONCE for the union of
    all pending setups and sliced per setup in memory, instead of one
    get_ticks_since query per setup (was O(pending x ticks-in-window)).
    The per-setup slice is exactly the set the per-setup query returned
    (fired < ts <= min(now, deadline), broker-only, ordered by ts,id), so
    resolutions are unchanged.
    """
    now_ts = time.time()
    pending = get_pending_setups()
    shared_ticks = []
    fired_candidates = []
    for s in pending:
        try:
            fired_candidates.append(_finite_number(s['fired_ts'], 'fired'))
        except (ValueError, TypeError, KeyError):
            continue
    if fired_candidates:
        shared_ticks = get_ticks_since(min(fired_candidates), end_ts=now_ts,
                                       broker_only=True)
    for s in pending:
        sid=s['id']
        try:
            entry,sl,tp,fired = (_finite_number(s[k],k) for k in ('entry','stop_loss','take_profit','fired_ts'))
            direction=s['direction']
            from signal_lifecycle import TIMEFRAME_SECONDS
            if s['timeframe'] not in TIMEFRAME_SECONDS:
                raise ValueError('Unsupported stored setup timeframe')
            if fired<=0 or fired>now_ts or direction not in {'BUY','SELL'} or not (0<sl<entry<tp if direction=='BUY' else 0<tp<entry<sl):
                raise ValueError('Invalid stored setup geometry or firing time')
        except ValueError as exc:
            warn_rate_limited(f'invalid_pending_setup_{sid}',str(exc))
            if resolve_setup(sid,'error',0,0,method='invalid_setup'):
                _record_coverage_for(sid,[],s.get('fired_ts') or now_ts,now_ts,'error',None)
            continue
        deadline=fired+86400; risk=abs(entry-sl);mxf=mxa=0.;count=0;resolved=False
        sample_ts=[]
        for tick in (t for t in shared_ticks if fired < t['ts'] <= min(now_ts,deadline)):
            try:
                stamp=stored_stamp(tick['observed_utc'],'stored broker timestamp')
                ts=_finite_number(tick['ts'],'stored tick timestamp')
                bid,ask=(_finite_number(tick[k],k) for k in ('bid','ask'))
                if min(bid,ask)<=0 or ask<bid or abs(stamp.timestamp()-ts)>1e-6:
                    raise ValueError('Invalid stored executable quote')
            except (ValueError,TypeError,KeyError):
                continue
            sample_ts.append(ts)
            p=bid if direction=='BUY' else ask;count+=1
            favorable=(p-entry) if direction=='BUY' else (entry-p)
            mxf=max(mxf,favorable);mxa=max(mxa,-favorable)
            stopped=p<=sl if direction=='BUY' else p>=sl
            targeted=p>=tp if direction=='BUY' else p<=tp
            if stopped or targeted:
                # Stop gaps use the observed side; targets use the conservative
                # limit boundary. Neither is a broker/demo execution receipt.
                exit_price=p if stopped else tp
                pnl=(exit_price-entry)/risk*(1 if direction=='BUY' else -1)
                outcome='loss' if stopped else 'win'
                if resolve_setup(sid,outcome,exit_price,pnl,count,mxf,mxa,
                              'sampled_bid_ask',observed_at=stamp):
                    _record_coverage_for(sid,sample_ts,fired,ts,outcome,ts)
                resolved=True;break
        if not resolved and now_ts>=deadline:
            if resolve_setup(sid,'expired',0,0,count,mxf,mxa,'observation_timeout',
                          observed_at=datetime.fromtimestamp(deadline,timezone.utc)):
                _record_coverage_for(sid,sample_ts,fired,deadline,'expired',None)

def _record_coverage_for(sid, sample_ts, window_start, window_end, outcome, crossing_ts):
    """Assess and persist quote coverage for one resolved setup.

    Coverage is evidence about the samples behind an outcome; it never
    rewrites the outcome. Failures here must not break resolution.
    """
    try:
        from quote_coverage import assess_coverage
        record = assess_coverage(sample_ts, window_start, window_end,
                                 outcome=outcome, crossing_ts=crossing_ts)
        record_coverage(sid, record)
    except Exception as exc:  # coverage is advisory metadata
        warn_rate_limited(f'coverage_record_{sid}', str(exc))


def record_coverage(sid, record):
    with _write_connection() as conn:
        conn.execute(
            """INSERT INTO setup_coverage(setup_id,coverage_version,state,first_quote_utc,
               last_quote_utc,sample_count,max_gap_seconds,interruptions,window_complete,
               threshold_seconds,updated_utc) VALUES (?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(setup_id) DO UPDATE SET coverage_version=excluded.coverage_version,
               state=excluded.state,first_quote_utc=excluded.first_quote_utc,
               last_quote_utc=excluded.last_quote_utc,sample_count=excluded.sample_count,
               max_gap_seconds=excluded.max_gap_seconds,interruptions=excluded.interruptions,
               window_complete=excluded.window_complete,threshold_seconds=excluded.threshold_seconds,
               updated_utc=excluded.updated_utc""",
            (int(sid), int(record.get("coverage_version", 1)), str(record.get("state", "unknown")),
             str(record.get("first_quote_utc", "")), str(record.get("last_quote_utc", "")),
             int(record.get("sample_count", 0)), float(record.get("max_gap_seconds", 0)),
             int(record.get("interruptions", 0)), 1 if record.get("window_complete") else 0,
             float(record.get("threshold_seconds", 0)),
             datetime.now(timezone.utc).isoformat()))


def get_coverage(sid):
    """Coverage for one setup. Rows with no record (everything resolved
    before v2.5.137, and manual resolutions) are 'unknown' — never
    retroactively declared reliable."""
    with _read_connection() as conn:
        row = conn.execute("SELECT * FROM setup_coverage WHERE setup_id=?", (int(sid),)).fetchone()
    if row is None:
        return {"setup_id": int(sid), "coverage_version": 0, "state": "unknown",
                "first_quote_utc": "", "last_quote_utc": "", "sample_count": 0,
                "max_gap_seconds": 0.0, "interruptions": 0, "window_complete": False,
                "threshold_seconds": 0.0, "updated_utc": ""}
    result = dict(row)
    result["window_complete"] = bool(result["window_complete"])
    return result


def coverage_summary(setup_ids):
    counts = {"observed-crossing": 0, "insufficient-or-unknown": 0,
              "expiry": 0, "error": 0, "unknown": 0}
    if not setup_ids:
        return counts
    with _read_connection() as conn:
        rows = conn.execute(
            "SELECT setup_id,state FROM setup_coverage WHERE setup_id IN (%s)"
            % ",".join("?" * len(setup_ids)), [int(i) for i in setup_ids]).fetchall()
    seen = {r["setup_id"]: r["state"] for r in rows}
    for sid in setup_ids:
        state = seen.get(int(sid), "unknown")
        counts[state if state in counts else "unknown"] += 1
    return counts


def coverage_observed_stats():
    """Observed quote-coverage extremes over stored records (v2.5.149).

    Read-only companion to the provisional thresholds
    (quote_coverage.DEFAULT_CONFIG): how many coverage records exist,
    the largest in-window gap any of them saw, and the fewest samples
    any window had. This is the evidence a real-feed season judges
    the thresholds against; it changes no threshold and classifies
    nothing. Legacy/absent records (coverage_version 0) are excluded.
    Returns None when no coverage record exists yet."""
    with _read_connection() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS records, MAX(max_gap_seconds) AS largest_gap,"
            " MIN(sample_count) AS fewest_samples FROM setup_coverage "
            "WHERE coverage_version>=1").fetchone()
    if not row or not row["records"]:
        return None
    return {"records": int(row["records"]),
            "largest_gap_seconds": float(row["largest_gap"] or 0.0),
            "fewest_samples": int(row["fewest_samples"] or 0)}


# --- Scan-cycle journal (v2.5.137 Step 3b; ownership/lease v2.5.138 T3) ---
# Per-cycle writes (ticks, setups, resolutions, publication) are not one
# transaction. The journal gives each cycle a durable ID and staged /
# committed markers so a crash mid-cycle is detectable on restart and
# recovery is idempotent. It does not claim cross-store atomicity.
#
# Ownership/lease (v2.5.138): every staged cycle carries the identity of
# the process that began it plus a heartbeat. recover_cycles() reaps a
# staged cycle only when it is (a) legacy/unowned, (b) owned by THIS
# process (a same-process caller recovering at startup owns its staged
# rows by definition), or (c) owned by another process whose heartbeat
# is older than the lease — a live peer's in-flight cycle is never
# mislabelled as crashed. Trade-off, stated plainly: a crashed peer's
# cycle is annotated at the first recovery pass AFTER its lease expires
# (default 300 s), not instantly.

PROCESS_OWNER = f"pid{os.getpid()}-{uuid.uuid4().hex[:12]}"
DEFAULT_CYCLE_LEASE_SECONDS = 300.0
# A heartbeat further than this ahead of the reader's clock is
# garbage, not a live peer (v2.5.152 Bundle A, audit B-I3): a
# forward-then-corrected clock otherwise wedges the staged cycle
# unreapable until real time passes stamp+lease. One day is far
# beyond any plausible clock skew between two processes on one
# machine, so a merely skewed peer is still never reaped early.
# Mirrored in trade_ledger.py; tests pin the two equal.
FUTURE_HEARTBEAT_CAP_SECONDS = 86400.0


def begin_cycle(cycle_id=None, scan_count=0, owner=None):
    """Stage a cycle and return its durable ID (generated when omitted)."""
    cid = str(cycle_id) if cycle_id else uuid.uuid4().hex
    now = datetime.now(timezone.utc).isoformat()
    with _write_connection() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO scan_cycles(cycle_id,state,scan_count,started_utc,owner,heartbeat_utc) VALUES (?,?,?,?,?,?)",
            (cid, "staged", int(scan_count), now, str(owner) if owner else PROCESS_OWNER, now))
    return cid


def heartbeat_cycle(cycle_id):
    """Refresh a staged cycle's lease heartbeat."""
    with _write_connection() as conn:
        conn.execute(
            "UPDATE scan_cycles SET heartbeat_utc=? WHERE cycle_id=? AND state='staged'",
            (datetime.now(timezone.utc).isoformat(), str(cycle_id)))


def commit_cycle(cycle_id):
    """Commit a cycle and report what the journal recorded.

    Returns 'committed' for a staged cycle. If the cycle had already
    been reaped as 'recovered_incomplete' (its lease lapsed during one
    very long phase, v2.5.140 T3) but the owner did finish, the state
    becomes 'committed_after_recovery' — the name records both facts
    instead of leaving a completed cycle permanently mislabelled.
    'already_committed' for a repeat commit; 'unknown' when no such
    cycle exists."""
    now = datetime.now(timezone.utc).isoformat()
    cid = str(cycle_id)
    with _write_connection() as conn:
        cur = conn.execute(
            "UPDATE scan_cycles SET state='committed',committed_utc=?,heartbeat_utc=? WHERE cycle_id=? AND state='staged'",
            (now, now, cid))
        if cur.rowcount:
            return "committed"
        cur = conn.execute(
            "UPDATE scan_cycles SET state='committed_after_recovery',committed_utc=?,heartbeat_utc=? WHERE cycle_id=? AND state='recovered_incomplete'",
            (now, now, cid))
        if cur.rowcount:
            return "committed_after_recovery"
        row = conn.execute("SELECT state FROM scan_cycles WHERE cycle_id=?",
                           (cid,)).fetchone()
    if row is None:
        return "unknown"
    if row["state"] in ("committed", "committed_after_recovery"):
        return "already_committed"
    return row["state"]


def _stamp_epoch(value):
    try:
        return datetime.fromisoformat(str(value)).timestamp()
    except (TypeError, ValueError):
        return None


def recover_cycles(lease_seconds=DEFAULT_CYCLE_LEASE_SECONDS):
    """Mark reapable staged-but-uncommitted cycles recovered_incomplete.

    A staged cycle is reapable when it is unowned (legacy rows), owned
    by this process, its heartbeat (falling back to its start stamp)
    is older than lease_seconds, or that stamp is more than
    FUTURE_HEARTBEAT_CAP_SECONDS ahead of this clock (garbage from a
    forward-then-corrected clock, never a live peer — B-I3).
    Returns how many cycles were marked.
    Idempotent: a second call marks none. Research rows written by an
    incomplete cycle are left intact — recovery annotates, it never
    rewrites history."""
    now = time.time()
    with _read_connection() as conn:
        rows = conn.execute(
            "SELECT cycle_id,owner,heartbeat_utc,started_utc FROM scan_cycles WHERE state='staged'"
        ).fetchall()
    reapable = []
    for row in rows:
        owner = row["owner"] or ""
        if owner in ("", PROCESS_OWNER):
            reapable.append(row["cycle_id"])
            continue
        stamp = _stamp_epoch(row["heartbeat_utc"])
        if stamp is None:
            stamp = _stamp_epoch(row["started_utc"])
        if (stamp is None or now - stamp > float(lease_seconds)
                or stamp - now > FUTURE_HEARTBEAT_CAP_SECONDS):
            reapable.append(row["cycle_id"])
    if not reapable:
        return 0
    with _write_connection() as conn:
        cur = conn.execute(
            "UPDATE scan_cycles SET state='recovered_incomplete' WHERE state='staged' AND cycle_id IN (%s)"
            % ",".join("?" * len(reapable)), reapable)
        return cur.rowcount


def cycle_state(cycle_id):
    with _read_connection() as conn:
        row = conn.execute("SELECT state FROM scan_cycles WHERE cycle_id=?",
                           (str(cycle_id),)).fetchone()
    return row["state"] if row else None


# The journal's state vocabulary (v2.5.149: named once so the API
# filter, the panel chips and this read cannot drift apart).
JOURNAL_STATES = ("committed", "committed_after_recovery",
                  "recovered_incomplete", "staged")

# The journal's time-window vocabulary (v2.5.150 Bundle C): the
# explicit windows the API accepts and the panel offers, named once
# for the same reason. Labels follow the digest's period spelling
# (24h / 7d); the window is a look-back from the server's clock,
# applied to started_utc — the same stamp cycle_summary_since()
# windows on.
JOURNAL_WINDOWS = {"24h": timedelta(hours=24),
                   "7d": timedelta(days=7),
                   "30d": timedelta(days=30)}


def _parse_window_bound(since_utc, *, legacy_naive_utc=False):
    """Validate a window bound; return it as an aware UTC datetime.

    Accepts a timezone-aware datetime or an ISO-8601 string
    carrying an offset ('Z' allowed); the bound is normalised to
    UTC, so the same instant written with any offset windows
    identically (v2.5.152 Bundle A, audit B-I3 — the digest's
    cycle_summary_since bound was previously compared raw).
    Anything else — empty, unparseable, wrong type — is a caller
    error (ValueError), never silently an unbounded read.

    ``legacy_naive_utc`` is for the digest-facing summaries
    (cycle_summary_since / setups_resolved_since), whose
    long-standing callers pass a naive or date-only bound: that
    bound is read as UTC, explicitly, instead of being compared
    lexicographically against aware stamps. The journal list
    read stays strict: a naive bound there is a caller error."""
    if isinstance(since_utc, datetime):
        stamp = since_utc
    elif isinstance(since_utc, str) and since_utc.strip():
        text = since_utc.strip()
        if text.endswith(("Z", "z")):
            text = text[:-1] + "+00:00"
        try:
            stamp = datetime.fromisoformat(text)
        except ValueError:
            raise ValueError(
                f"invalid journal since_utc: {since_utc!r}") from None
    else:
        raise ValueError(f"invalid journal since_utc: {since_utc!r}")
    if stamp.tzinfo is None:
        if not legacy_naive_utc:
            raise ValueError(
                f"journal since_utc must carry a timezone: {since_utc!r}")
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(timezone.utc)


def _normalise_since_utc(since_utc):
    """The strict journal bound as a UTC ISO stamp (see
    _parse_window_bound)."""
    return _parse_window_bound(since_utc).isoformat()


def _stored_instant(value):
    """A stored stamp as an aware UTC datetime, or None.

    Strict via ledger_identity.stored_stamp: naive, garbage and
    over-precise stamps have no instant. Windowed reads exclude
    them instead of letting lexicographic comparison sort them
    into every window (B-I3); unwindowed reads still show the
    rows, so history is never silently dropped from the plain
    list."""
    try:
        return stored_stamp(value, "journal timestamp")
    except (ValueError, TypeError, OverflowError):
        return None


def _in_window(value, since, until):
    """Parse-correct, upper-bounded window membership: the stored
    stamp must parse strictly and lie in [since, until]. There is
    deliberately no future-skew tolerance — a stamp ahead of the
    reader's clock is future-dated and belongs to no past window;
    the panel labels it future-dated and Bundle C's doctor check
    will count such rows."""
    instant = _stored_instant(value)
    return instant is not None and since <= instant <= until


def _window_prefilter(column, since, until):
    """Coarse SQL prefilter bounding a windowed scan.

    julianday() parses offsets correctly and returns NULL for
    garbage, but its float precision and its naive-as-UTC reading
    make it unfit to decide membership; widened by a day on each
    side it only bounds which rows Python then judges exactly
    with _in_window. Returns (clause, params)."""
    return (f"julianday({column}) BETWEEN julianday(?) AND julianday(?)",
            [(since - timedelta(days=1)).isoformat(),
             (until + timedelta(days=1)).isoformat()])


def recent_cycles(limit=20, state=None, since_utc=None, offset=0,
                  until_utc=None):
    """Newest scan-cycle journal rows, newest first (v2.5.142, FE2).

    The journal's first list read: until now the only read API was
    cycle_state() for a single known id, so the honesty machinery of
    v2.5.137–140 (leases, recovery, committed_after_recovery) was
    invisible outside the database file. Read-only; ordering is by
    insertion (rowid), which matches begin order even when two cycles
    share a start timestamp.

    v2.5.149: optional exact-state filter. Filtering selects rows; it
    never rewrites a state — a recovered_incomplete cycle found via
    the filter is still recovered_incomplete. An unknown state is a
    caller error (ValueError), never silently an unfiltered read.

    v2.5.150 Bundle C: optional time window. since_utc bounds
    started_utc from below, inclusive, so a cycle that started
    exactly at the bound is in the window. State and window combine
    (both predicates, limit applied after filtering). An invalid
    bound is a ValueError, never silently an unbounded read;
    filtering still never rewrites a state.

    v2.5.152 Bundle A (B-I3): the window is parse-correct and
    upper-bounded — a row is in the window only when started_utc
    parses strictly (offset stamps judged by instant, not string)
    and lies in [since_utc, now]. Future-dated and unparseable
    rows are excluded from every window instead of appearing in
    all of them; the unwindowed list still shows them, honestly
    labelled by the panel, so no history is silently dropped.

    v2.5.158 Bundle B: optional ``offset`` pages past the 500
    cap — ``OFFSET ?`` on the same query (one-line
    parameterised change), or a slice of the Python-filtered
    windowed list. ``total`` (where the caller asks for it)
    stays the matching count; an out-of-range offset returns
    an empty page, never an error. Unlike the outcomes tail,
    the journal read has no bounded-tail cap to disclose: the
    SQL read pages the whole matching set.

    v2.5.160 Bundle A: optional ``until_utc`` pins the
    window's upper bound (see _journal_filter) — without it
    ``until`` is the reader's clock on every call, so a
    boundary record can age out between page fetches."""
    count, skip, where, params, window = _journal_filter(
        limit, state, since_utc, offset, until_utc)
    query = ("SELECT cycle_id,state,scan_count,started_utc,committed_utc,"
             "owner,heartbeat_utc FROM scan_cycles " + where +
             "ORDER BY rowid DESC")
    with _read_connection() as conn:
        if window is None:
            rows = conn.execute(query + " LIMIT ? OFFSET ?",
                                params + [count, skip]).fetchall()
            return [dict(row) for row in rows]
        rows = conn.execute(query, params).fetchall()
    since, until = window
    matched = [dict(row) for row in rows
               if _in_window(row["started_utc"], since, until)]
    return matched[skip:skip + count]


def _journal_filter(limit, state, since_utc, offset=0, until_utc=None):
    """Validate the journal read filters once for every reader.

    Returns (capped limit, offset, WHERE fragment or "", bound params,
    window or None) where window is the exact (since, until)
    pair Python judges membership against; the WHERE fragment
    carries only the state predicate and the coarse julianday
    prefilter. An unknown state or an invalid bound is a
    ValueError, never a silently unfiltered/unbounded read.

    v2.5.160 Bundle A (audit L1): optional ``until_utc`` pins
    the window's upper bound the same strict way — without it
    ``until`` is the reader's clock on every call, so a record
    within the inter-fetch gap of the boundary ages out
    between page 1 and page 2 and appears on neither page.
    The route passes the first page's pinned since plus the
    fixed window as ``until`` (since + window), so a paged
    windowed read judges every page against one fixed
    interval. ``until_utc`` without ``since_utc`` is ignored:
    an upper bound alone is not a window.
    """
    try:
        count = int(limit)
    except (TypeError, ValueError, OverflowError):
        count = 20
    count = max(1, min(count, 500))
    try:
        skip = int(offset)
    except (TypeError, ValueError, OverflowError):
        skip = 0
    skip = max(0, skip)
    if state is not None and state not in JOURNAL_STATES:
        raise ValueError(f"unknown journal state: {state!r}")
    clauses = []
    params = []
    if state is not None:
        clauses.append("state=?")
        params.append(state)
    window = None
    if since_utc is not None:
        since = _parse_window_bound(since_utc)
        until = _parse_window_bound(until_utc) \
            if until_utc is not None else datetime.now(timezone.utc)
        window = (since, until)
        clause, prefilter_params = _window_prefilter(
            "started_utc", since, until)
        clauses.append(clause)
        params.extend(prefilter_params)
    where = "WHERE " + " AND ".join(clauses) + " " if clauses else ""
    return count, skip, where, params, window


def recent_cycles_with_total(limit=20, state=None, since_utc=None,
                             offset=0, until_utc=None):
    """recent_cycles() plus how many cycles match the filters in all.

    v2.5.151 Bundle C, for the CSV export: the rows and the matching
    total are read on one connection under the same predicates, so
    the export can state its truncation honestly (showing X of Y)
    instead of silently capping at the limit. Same validation, same
    ordering, same never-upgrade-a-state rule, and (v2.5.152
    Bundle A) the same parse-correct upper-bounded window as
    recent_cycles(). Returns (rows, total)."""
    rows, total, _by_state = recent_cycles_with_summary(
        limit, state=state, since_utc=since_utc, offset=offset,
        until_utc=until_utc)
    return rows, total


def recent_cycles_with_summary(limit=20, state=None, since_utc=None,
                               offset=0, until_utc=None):
    """Journal rows, matching total and by-state counts (Bundle C).

    v2.5.152 Bundle C (audit section 5b): the JSON journal gains the
    total the CSV path already had, plus a by-state summary, read
    on one connection under the same predicates as the rows.

    Semantics, deliberately two scopes, labelled as such by the
    caller: ``total`` matches BOTH filters (state and window),
    exactly like recent_cycles_with_total(); ``by_state`` respects
    the window only and ignores the state filter, so selecting a
    state chip does not collapse the breakdown to that one state.
    With no window, by_state is all-time and therefore includes
    the future-dated/unparseable rows the unwindowed list shows;
    with a window it uses the same parse-correct [since, now]
    membership as the rows, so those rows are excluded from both.
    by_state is zero-filled over JOURNAL_STATES; a stored state
    outside the vocabulary counts under "other" (never echoed
    verbatim, never upgraded), so the counts always sum to the
    number of cycles in the by-state scope. Returns
    (rows, total, by_state).

    v2.5.158 Bundle B: optional ``offset`` pages past the 500
    cap — ``OFFSET ?`` on the same query, or a slice of the
    Python-filtered windowed list. ``total`` and ``by_state``
    are unpaged (they describe the whole matching set, so the
    panel can say which page it is on); only the rows move."""
    count, skip, where, params, window = _journal_filter(
        limit, state, since_utc, offset, until_utc)
    query = ("SELECT cycle_id,state,scan_count,started_utc,committed_utc,"
             "owner,heartbeat_utc FROM scan_cycles " + where +
             "ORDER BY rowid DESC")
    by_state = {name: 0 for name in JOURNAL_STATES}
    by_state["other"] = 0

    def tally(stored_state, amount=1):
        key = stored_state if stored_state in JOURNAL_STATES else "other"
        by_state[key] += amount

    with _read_connection() as conn:
        if window is None:
            rows = conn.execute(query + " LIMIT ? OFFSET ?",
                                params + [count, skip]).fetchall()
            total = conn.execute(
                "SELECT COUNT(*) FROM scan_cycles " + where,
                params).fetchone()[0]
            for row in conn.execute(
                    "SELECT state,COUNT(*) FROM scan_cycles "
                    "GROUP BY state"):
                tally(row[0], int(row[1]))
            return [dict(row) for row in rows], int(total), by_state
        rows = conn.execute(query, params).fetchall()
        since, until = window
        clause, prefilter_params = _window_prefilter(
            "started_utc", since, until)
        summary_rows = conn.execute(
            "SELECT state,started_utc FROM scan_cycles WHERE " + clause,
            prefilter_params).fetchall()
    matched = [dict(row) for row in rows
               if _in_window(row["started_utc"], since, until)]
    for row in summary_rows:
        if _in_window(row["started_utc"], since, until):
            tally(row["state"])
    return matched[skip:skip + count], len(matched), by_state


# v2.5.153 Bundle C (audit F3/F4): journal trends and retention.
#
# Trend vocabulary: a cycle is "ready" when it finished
# (committed, committed_after_recovery) and "withheld" when it did
# not finish or is still in flight (recovered_incomplete, staged —
# the same word the digest uses for recovered_incomplete). A stored
# state outside both lists is neither: it breaks a streak run,
# because continuity cannot be claimed through an unknown state.
JOURNAL_READY_STATES = ("committed", "committed_after_recovery")
JOURNAL_WITHHELD_STATES = ("recovered_incomplete", "staged")
# Retention default (audit F4): generous, opt-in, never automatic.
# The effective retention is never shorter than the longest served
# window, so a prune can only delete rows outside every window the
# panel and the digest serve.
DEFAULT_JOURNAL_RETENTION_DAYS = 90
JOURNAL_LONGEST_WINDOW = max(JOURNAL_WINDOWS.values())


def _empty_by_state():
    """Zero-filled by-state counts, unknown states under "other"."""
    counts = {name: 0 for name in JOURNAL_STATES}
    counts["other"] = 0
    return counts


def journal_trends(now=None):
    """Per-window trend and ready/withheld streak counts (F3).

    Read-only aggregation over the existing journal rows; no
    schema change, no writes. For every served window the counts
    for the current window [now-span, now] and the prior window of
    the same length [now-2*span, now-span) are returned, each
    zero-filled over JOURNAL_STATES with unknown states under
    "other" — the same honesty rules as recent_cycles_with_summary.

    v2.5.154 Bundle A (audit L1/L2): the read is SQL-prefiltered
    to 2x the longest served window (the same _window_prefilter
    the windowed reads use), so a poll no longer scans the whole
    journal as it grows; and the streak walk is bounded to the
    longest served window (30d) — a run whose newest row is older
    than that reports no streak, and a run that reaches back
    past it is capped there. The walk is time-ordered by
    started_utc (rowid breaks ties), so an out-of-order insert
    cannot invert the run (v2.5.155 Bundle A, audit I3). ``streak_newest_age_seconds`` is the
    age in seconds of the newest row in the streak (None when
    there is no streak), so the panel can say "Latest run" for a
    run that is no longer current instead of calling it current.
    ``excluded`` counts only the future-dated rows the bounded
    read actually sees: rows older than the prefilter (and
    unparseable rows, which the julianday prefilter cannot place)
    are outside every served window and are not counted one by
    one. Future-dated and unparseable rows are in no window and
    no streak (they are skipped without breaking a run).
    ``streak_broken_by_unknown`` (v2.5.157 Bundle A, audit L3)
    is True only when the newest row the streak walk sees is in
    an unrecognised state, so the run line can disclose it
    instead of a bare "No current run."; it is never counted in
    ``excluded``.
    The pure aggregation lives in journal_trends_from_rows below,
    so the doctor — which must read through its own read-only
    --data-dir URI instead of this module's configured path —
    renders the same numbers from its own read.
    Returns a plain dict.
    """
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        raise ValueError("journal_trends now must carry a timezone")
    prefilter_since = moment - 2 * JOURNAL_LONGEST_WINDOW
    clause, prefilter_params = _window_prefilter(
        "started_utc", prefilter_since, moment)
    with _read_connection() as conn:
        rows = conn.execute(
            "SELECT state,started_utc FROM scan_cycles WHERE "
            + clause + " ORDER BY started_utc DESC, rowid DESC",
            prefilter_params).fetchall()
    return journal_trends_from_rows(rows, moment)


def journal_trends_from_rows(rows, now=None):
    """Per-window trend and ready/withheld streak counts from rows.

    The pure aggregation behind journal_trends(): ``rows`` are
    (state, started_utc) pairs in any order — the walk sorts them
    newest-first by started_utc (rowid breaks ties only inside
    journal_trends' own fetch, which already orders that way).
    The caller supplies the read scope, and ``excluded`` inherits
    it: journal_trends() passes the SQL-prefiltered bounded read,
    so its ``excluded`` counts only the rows that read sees (see
    its docstring); a caller passing the whole journal — the
    doctor's one-shot read-only check — counts every
    future-dated or unparseable row in the table. Either way the
    wording at the call site must match the scope it read.
    Read-only, no writes; returns a plain dict.
    """
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        raise ValueError("journal_trends_from_rows now must carry "
                         "a timezone")
    windows = {}
    for name, span in JOURNAL_WINDOWS.items():
        windows[name] = {"current": _empty_by_state(),
                         "prior": _empty_by_state(),
                         "current_total": 0, "prior_total": 0}
    excluded = 0
    ready = withheld = 0
    run_kind = None
    streak_done = False
    streak_newest_age_seconds = None
    # v2.5.157 Bundle A (audit L3): whether the newest row the
    # streak walk sees is in an unrecognised state. The walk
    # stops at that row with no run, so without this flag the
    # panel/digest/doctor all say "No current run." with no
    # hint that an unrecognised row broke the run. The flag is
    # set only when the newest walk row itself is unknown — a
    # foreign row underneath a run does not set it, and neither
    # does a row older than the streak cutoff (that run is
    # stale, not broken). It is never folded into ``excluded``,
    # which is defined as future/unparseable rows.
    streak_broken_by_unknown = False
    streak_cutoff = moment - JOURNAL_LONGEST_WINDOW
    # Parse once and sort newest-first, so the walk does not
    # depend on the caller's row order (the doctor reads the
    # whole table unordered; journal_trends' own fetch already
    # arrives in this order, and the sort is stable so its
    # rowid tiebreak for equal stamps is preserved).
    # Unparseable stamps sort last — they are excluded before
    # the walk sees them.
    parsed = [(row[0], _stored_instant(row[1])) for row in rows]
    parsed.sort(key=lambda pair: (pair[1] is not None,
                                  pair[1] or datetime.min.replace(
                                      tzinfo=timezone.utc)),
                reverse=True)
    for state, instant in parsed:
        if instant is None or instant > moment:
            excluded += 1
            continue
        for name, span in JOURNAL_WINDOWS.items():
            current_since = moment - span
            if current_since <= instant <= moment:
                bucket = windows[name]["current"]
                windows[name]["current_total"] += 1
            elif moment - 2 * span <= instant < current_since:
                bucket = windows[name]["prior"]
                windows[name]["prior_total"] += 1
            else:
                continue
            key = state if state in JOURNAL_STATES else "other"
            bucket[key] += 1
        # The streak walk is newest-first and stops at the first
        # row that is not the run's kind (or is neither kind) — but
        # it must never stop the window tally above, which covers
        # every row. A separate flag ends the streak only. The
        # walk is also bounded to the longest served window: the
        # first row older than it ends the run, so a stale run
        # can neither be reported nor extended (audit L1).
        # v2.5.155 Bundle A (audit I3): the walk is time-ordered
        # (started_utc DESC, rowid DESC as the tiebreak for two
        # rows sharing a stamp) instead of rowid-ordered, so a
        # backfilled or clock-skewed insert cannot invert the
        # reported run. The sort is over the prefiltered subset
        # only, so it adds no scan to the M1 cost work; rows the
        # strict parser rejects still sort by their stored text
        # but are excluded above before the walk sees them.
        if streak_done:
            continue
        if instant < streak_cutoff:
            streak_done = True
            continue
        if state in JOURNAL_READY_STATES:
            kind = "ready"
        elif state in JOURNAL_WITHHELD_STATES:
            kind = "withheld"
        else:
            # The newest walk row is unrecognised: no run can
            # be current, and the call sites disclose that
            # instead of a bare "No current run." — but only
            # when no run has started yet (run_kind is None),
            # i.e. this row is the newest the walk sees. A
            # foreign row underneath a run ends it silently,
            # as before.
            if run_kind is None:
                streak_broken_by_unknown = True
            streak_done = True
            continue
        if run_kind is None:
            run_kind = kind
            streak_newest_age_seconds = int(
                (moment - instant).total_seconds())
        if kind != run_kind:
            streak_done = True
            continue
        if kind == "ready":
            ready += 1
        else:
            withheld += 1
    return {"windows": windows,
            "streaks": {"ready": ready, "withheld": withheld},
            "streak_newest_age_seconds": streak_newest_age_seconds,
            "streak_broken_by_unknown": streak_broken_by_unknown,
            "excluded": excluded,
            "generated_at": moment.isoformat()}


def _validate_retention_days(retention_days):
    """A retention is a whole number of days, at least one."""
    if (isinstance(retention_days, bool)
            or not isinstance(retention_days, int)
            or retention_days < 1):
        raise ValueError(
            "retention_days must be a whole number of days >= 1, "
            f"got {retention_days!r}")
    return retention_days


def prune_journal_rows(conn, retention_days=DEFAULT_JOURNAL_RETENTION_DAYS,
                       now=None):
    """Delete prunable scan_cycles rows on an open writable connection.

    The bounded, opt-in retention (audit F4): only rows in a
    terminal state (committed, committed_after_recovery,
    recovered_incomplete) whose start stamp parses and lies before
    the cutoff are deleted. The cutoff is now minus the effective
    retention — the requested days floored at the longest served
    window, so no row inside any served window is ever deleted.
    Never deleted, whatever their age: staged rows (a cycle in
    flight, or one awaiting its recovery annotation — the prune
    must not do the recovery pass's job, and a live annotation
    survives it), future-dated rows, and unparseable rows (no
    instant, so no proof they are outside the windows). The
    connection must be writable; the caller owns the transaction
    (the _write_connection wrapper commits). Returns a report
    dict — deleted, retained and skipped counts, the requested
    and effective retention, and the cutoff — so the prune is
    observable, never silent.
    """
    requested = _validate_retention_days(retention_days)
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        raise ValueError("prune now must carry a timezone")
    effective_days = max(requested, JOURNAL_LONGEST_WINDOW.days)
    cutoff = moment - timedelta(days=effective_days)
    rows = conn.execute(
        "SELECT cycle_id,state,started_utc FROM scan_cycles").fetchall()
    delete = []
    skipped_staged = skipped_bad = 0
    for row in rows:
        if row[1] == "staged":
            skipped_staged += 1
            continue
        instant = _stored_instant(row[2])
        if instant is None or instant > moment:
            skipped_bad += 1
            continue
        if instant < cutoff:
            delete.append(row[0])
    if delete:
        conn.execute(
            "DELETE FROM scan_cycles WHERE cycle_id IN (%s)"
            % ",".join("?" * len(delete)), delete)
    return {"deleted": len(delete),
            "retained": len(rows) - len(delete),
            "skipped_staged": skipped_staged,
            "skipped_unparseable_or_future": skipped_bad,
            "retention_days": effective_days,
            "requested_retention_days": requested,
            "cutoff_utc": cutoff.isoformat(),
            "total": len(rows)}


def prune_scan_cycles(retention_days=DEFAULT_JOURNAL_RETENTION_DAYS,
                      now=None):
    """Opt-in retention prune of the research journal (see
    prune_journal_rows for the rules). Operates on the configured
    research database; nothing runs automatically — the caller
    (the doctor's --prune-journal-days flag) opts in explicitly.
    Returns the same report dict as prune_journal_rows."""
    with _write_connection() as conn:
        return prune_journal_rows(conn, retention_days, now=now)


def cycle_summary_since(since_utc):
    """Journal state counts for cycles started in [since, now].

    Companion to recent_cycles() for windowed summaries (the FE3
    research digest): counts by state over the whole window, not a
    capped recent slice. Read-only.

    v2.5.152 Bundle A (B-I3): the bound is normalised (any offset
    judged by instant; a legacy naive/date-only bound read as
    UTC) and the window is parse-correct and upper-bounded, so
    future-dated, offset-stamped and garbage rows no longer land
    in every digest period. An unparseable bound is a ValueError
    (the digest's _safe turns it into its honest unavailable
    shape), never a silently empty or unbounded count."""
    since = _parse_window_bound(since_utc, legacy_naive_utc=True)
    until = datetime.now(timezone.utc)
    clause, params = _window_prefilter("started_utc", since, until)
    with _read_connection() as conn:
        rows = conn.execute(
            "SELECT state,started_utc FROM scan_cycles WHERE " + clause,
            params).fetchall()
    counts = {}
    for row in rows:
        if _in_window(row["started_utc"], since, until):
            counts[row["state"]] = counts.get(row["state"], 0) + 1
    counts["total"] = sum(counts.values())
    return counts


def setups_resolved_since(since_utc):
    """Setups whose outcome resolved in [since, now] (v2.5.142, FE3).

    Resolution time is the setup's exit stamp; rows resolved before
    exit stamps were recorded fall back to their firing stamp, so a
    legacy row is counted in the window it resolved-or-fired rather
    than silently dropped. Read-only; returns plain dicts ordered by
    resolution instant, then id.

    v2.5.152 Bundle A (B-I3): same bound normalisation and
    parse-correct upper-bounded window as cycle_summary_since —
    a future-dated or unparseable resolution stamp belongs to no
    digest period."""
    since = _parse_window_bound(since_utc, legacy_naive_utc=True)
    until = datetime.now(timezone.utc)
    column = "COALESCE(NULLIF(exit_ts,''),fired_at)"
    clause, params = _window_prefilter(column, since, until)
    with _read_connection() as conn:
        rows = conn.execute(
            "SELECT id,name,direction,timeframe,grade,outcome,pnl_r,"
            "fired_at,exit_ts FROM setups "
            "WHERE outcome IN ('win','loss') AND " + clause,
            params).fetchall()
    matched = []
    for row in rows:
        stamp = row["exit_ts"] if row["exit_ts"] else row["fired_at"]
        instant = _stored_instant(stamp)
        if instant is not None and since <= instant <= until:
            matched.append((instant, row["id"], dict(row)))
    matched.sort(key=lambda item: (item[0], item[1]))
    return [row for _instant, _id, row in matched]


# v2.5.138 (T2): analytics result cache. The full recompute is
# superlinear in history size (measured ~1.2 s per call at 50k setups on
# the sandbox) and was paid on every dashboard refresh / API hit.
#
# v2.5.139 (T2): the key is scoped to the computation's actual inputs.
# _analytics_from_trades reads only `setups`; coverage_summary reads
# only `setup_coverage`; the remaining inputs are the bound research
# profile and the export history identity (history_id + clear_epoch).
# The key is therefore (history identity, analytics_state.revision,
# profile), where analytics_state.revision is bumped by triggers on
# setups and setup_coverage ONLY. The v2.5.138 key also included the
# export revision, which tick and signal writes bump every scan cycle —
# under the realistic pattern (cycle writes between dashboard polls)
# the measured hit rate was 0%. Tick/signal writes cannot change any
# analytics input, so they no longer invalidate. On a hit the stored
# result is deep-copied (callers may mutate what they receive) and the
# 'generated' read stamp and the research_state block (metadata about
# the database, not a statistic) are refreshed — every displayed
# statistic is the cached computation.
_analytics_cache = {"key": None, "result": None}


def _analytics_cache_key(conn):
    state = conn.execute(
        "SELECT history_id,clear_epoch FROM research_export_state WHERE id=1"
    ).fetchone()
    analytics = conn.execute(
        "SELECT revision FROM analytics_state WHERE id=1").fetchone()
    profile = conn.execute(
        "SELECT account_identity_sha256,symbol,dataset_id FROM research_profile WHERE id=1"
    ).fetchone()
    return (
        tuple(state) if state else None,
        analytics[0] if analytics else 0,
        tuple(profile) if profile else None,
    )


def get_backtest_analytics():
    import copy
    with _read_connection() as conn:
        key = _analytics_cache_key(conn)
        if _analytics_cache["key"] == key and _analytics_cache["result"] is not None:
            cached = copy.deepcopy(_analytics_cache["result"])
            if "generated" in cached:
                cached["generated"] = datetime.now(timezone.utc).isoformat()
            cached["research_state"] = _export_state(conn)
            return cached
        profile = _guard_profile(conn)
        history = _export_state(conn)
        trades = [dict(r) for r in conn.execute("SELECT * FROM setups ORDER BY fired_ts ASC,id ASC").fetchall()]
    result = _analytics_from_trades(trades, profile)
    result["research_state"] = history
    # v2.5.137: quote-coverage summary over completed observations.
    # 'unknown' = resolved before coverage recording existed (or manually);
    # those rows are never retroactively declared reliable.
    resolved_ids = [t["id"] for t in trades if t["outcome"] in {"win", "loss"}]
    result["coverage"] = coverage_summary(resolved_ids)
    _analytics_cache["key"] = key
    _analytics_cache["result"] = copy.deepcopy(result)
    return result


def _analytics_from_trades(trades, profile, *, generated_at=None):
    trades = sorted(trades, key=lambda t: (t['fired_ts'], t['id']))
    total = len(trades)
    if not total: return {"analytics_contract":"stored-outcomes-v1","research_profile":profile,"ready":False,"total":0,"message":"No setups stored yet. Setups are saved automatically as the scanner runs."}
    # Expiry means the observation window ended without either boundary being
    # hit.  It is censored, not a loss, and must not dilute win rate or
    # expectancy.
    resolved = [t for t in trades if t["outcome"] in {"win", "loss"}]
    pending  = [t for t in trades if t["outcome"]=="pending"]
    wins     = [t for t in resolved if t["outcome"]=="win"]
    losses   = [t for t in resolved if t["outcome"]=="loss"]
    expired  = [t for t in trades if t["outcome"]=="expired"]
    errors = [t for t in trades if t["outcome"]=="error"]
    if not resolved:
        return {
            "analytics_contract":"stored-outcomes-v1","research_profile":profile,"ready":False, "total":total, "pending":len(pending),
            "expired":len(expired), "errors":len(errors),
            "message":f"{total} setups stored; no completed win/loss outcomes yet."
        }
    wr  = len(wins)/len(resolved)*100
    tr  = sum(t["pnl_r"] for t in resolved)
    awr = sum(t["pnl_r"] for t in wins)/len(wins) if wins else None
    alr = sum(t["pnl_r"] for t in losses)/len(losses) if losses else None
    gw  = sum(t["pnl_r"] for t in wins)
    gl  = abs(sum(t["pnl_r"] for t in losses))
    pf  = gw/gl if gl else None
    exp = tr / len(resolved)
    # Wilson score interval remains well behaved for small samples and makes
    # the uncertainty around a headline win rate explicit.
    z = 1.959963984540054
    n = len(resolved)
    p = len(wins) / n
    denominator = 1 + z*z/n
    centre = (p + z*z/(2*n)) / denominator
    margin = z * math.sqrt((p*(1-p) + z*z/(4*n))/n) / denominator
    win_rate_ci95 = [
        round(max(0.0, centre-margin)*100, 1),
        round(min(1.0, centre+margin)*100, 1),
    ]
    eq=pk=mdd=0.0; curve=[]
    # v2.5.140 (T1): curve witness + segment sums. The published curve
    # is truncated to the last 200 points and recent_trades to the last
    # 50, so increments outside those windows were previously checked
    # for sign/endpoint only. The witness publishes the largest single
    # win/loss of the full history and the max-drawdown peak/trough
    # (cum values + trade indices), and curve_segments the cumulative R
    # at every 50-trade boundary, so classify() can bound every
    # published increment and anchor every in-window segment sum.
    max_win=None; max_loss=None
    dd_peak=0.0; dd_trough=0.0; dd_peak_at=0; dd_trough_at=0; peak_at=0
    segments=[]
    for idx,t in enumerate(resolved,1):
        pnl=t["pnl_r"]
        if t["outcome"]=="win": max_win=pnl if max_win is None else max(max_win,pnl)
        else: max_loss=-pnl if max_loss is None else max(max_loss,-pnl)
        eq+=pnl
        if eq>pk: pk=eq; peak_at=idx
        if pk-eq>mdd: mdd=pk-eq; dd_peak=pk; dd_peak_at=peak_at; dd_trough=eq; dd_trough_at=idx
        curve.append({"ts":t["fired_at"][:16],"cum_r":round(eq,3),"outcome":t["outcome"]})
        if idx%50==0: segments.append({"trades":idx,"cum_r":round(eq,3)})
    curve_witness={"max_win_r":round(max_win,2) if max_win is not None else None,
                   "max_loss_r":round(max_loss,2) if max_loss is not None else None,
                   "dd_peak_r":round(dd_peak,3),"dd_trough_r":round(dd_trough,3),
                   "dd_peak_at":dd_peak_at,"dd_trough_at":dd_trough_at}
    strats={}
    for t in resolved:
        n=_sn(t["name"])
        if n not in strats: strats[n]={"total":0,"wins":0,"losses":0,"total_r":0.0}
        strats[n]["total"]+=1; strats[n]["total_r"]+=t["pnl_r"]
        if t["outcome"]=="win": strats[n]["wins"]+=1
        if t["outcome"]=="loss": strats[n]["losses"]+=1
    so={}
    for n,s in sorted(strats.items(),key=lambda x:x[1]["total"],reverse=True):
        wr2=s["wins"]/s["total"]*100 if s["total"] else 0
        so[n]={"total":s["total"],"wins":s["wins"],"losses":s["losses"],"win_rate":round(wr2,1),"total_r":round(s["total_r"],2),"avg_r":round(s["total_r"]/s["total"],2) if s["total"] else 0}
    # Never mix unknown or changed scoring policies or outcome methods into
    # an apparently comparable grade breakdown. Preserve rows; expose cohorts.
    grouped={}
    for t in resolved:
        policy=t.get("scoring_policy") or "unknown"
        method=t.get("resolution_method") or "unknown"
        key=(policy,method)
        if key not in grouped: grouped[key]=[]
        grouped[key].append(t)
    cohorts=[]
    for (policy,method), cohort in sorted(grouped.items()):
        comparable=(policy == "exclusive-matching-v2" and method == "sampled_bid_ask")
        grades={}
        if comparable:
            for t in cohort:
                grade=t.get("grade","C")
                if grade not in grades: grades[grade]={"total":0,"wins":0,"total_r":0.0}
                grades[grade]["total"]+=1;grades[grade]["total_r"]+=t["pnl_r"]
                if t["outcome"]=="win": grades[grade]["wins"]+=1
        grade_stats={g:{"total":d["total"],"wins":d["wins"],"win_rate":round(d["wins"]/d["total"]*100,1),"total_r":round(d["total_r"],2)} for g,d in grades.items()}
        cohorts.append({"scoring_policy":policy,"resolution_method":method,"total":len(cohort),"comparable":comparable,"by_grade":grade_stats})
    go=cohorts[0]["by_grade"] if len(cohorts)==1 and cohorts[0]["comparable"] else {}
    tf_stats={}
    for t in resolved:
        tf=t["timeframe"]
        if tf not in tf_stats: tf_stats[tf]={"total":0,"wins":0,"total_r":0.0}
        tf_stats[tf]["total"]+=1; tf_stats[tf]["total_r"]+=t["pnl_r"]
        if t["outcome"]=="win": tf_stats[tf]["wins"]+=1
    for tf in tf_stats:
        d=tf_stats[tf]; d["win_rate"]=round(d["wins"]/d["total"]*100,1); d["total_r"]=round(d["total_r"],2)
    recent=[{"id":t["id"],"name":t["name"],"direction":t["direction"],"timeframe":t["timeframe"],
             "grade":t.get("grade","C"),"confidence":t["confidence"],"entry":t["entry"],
             "sl":t["stop_loss"],"tp":t["take_profit"],"rr":t["rr"],"outcome":t["outcome"],
             "pnl_r":round(t["pnl_r"],2),"fired_at":t["fired_at"][:16],
             "exit_ts":t["exit_ts"][:16] if t["exit_ts"] else "","method":t["resolution_method"]}
            for t in sorted(resolved,key=lambda x:x["fired_ts"],reverse=True)[:50]]
    return {"analytics_contract":"stored-outcomes-v1","research_profile":profile,"ready":True,"generated":generated_at or datetime.now(timezone.utc).isoformat(),
            "total_trades":len(resolved),"pending":len(pending),"wins":len(wins),
            "losses":len(losses),"expired":len(expired),"errors":len(errors),
            "resolution_model":"SAMPLED_BID_ASK_BOUNDARIES_NOT_BROKER_FILLS",
            "legacy_outcomes_unrevalidated":sum(t["resolution_method"]!='sampled_bid_ask' for t in resolved),
            "excursion_unit":"PRICE_DISTANCE","win_rate":round(wr,1),
            "total_r":round(tr,2),"avg_win_r":round(awr,2) if awr is not None else None,"avg_loss_r":round(alr,2) if alr is not None else None,
            "profit_factor":round(pf,2) if pf is not None else None,"expectancy":round(exp,3),
            "win_rate_ci95":win_rate_ci95,
            "sample_gate":{
                "minimum_completed":30,
                "completed":len(resolved),
                "ready":len(resolved)>=30,
                "label":"PRELIMINARY" if len(resolved)<30 else "OBSERVATIONAL",
            },
            "max_drawdown_r":round(mdd,2),"curve_order":"setup_firing_time",
            "grade_cohorts":cohorts,"by_strategy":so,"by_grade":go,
            "by_timeframe":tf_stats,"equity_curve":curve[-200:],"recent_trades":recent,
            "curve_witness":curve_witness,"curve_segments":segments}

def _sn(name):
    for k in ["Resistance-Flip","Support-Flip"]:
        if k in name: return "S/R Flip Retest"
    if "Consolidation Breakout" in name: return "Consolidation Breakout"
    if "EMA Trend Pullback" in name: return "EMA Trend Continuation"
    if "Stop-Hunt Reversal" in name: return "Stop-Hunt Reversal"
    if "CHoCH" in name: return "CHoCH"
    if "Order Block" in name: return "Order Block"
    if "FVG" in name: return "FVG"
    if "OTE Zone" in name: return "ICT OTE"
    if "Alligator" in name: return "Alligator"
    if "EMA " in name: return "EMA Signal"
    if "RSI" in name: return "RSI Signal"
    if "MACD" in name: return "MACD Signal"
    if "Volume Spike" in name: return "Volume Spike"
    if "Engulfing" in name: return "Engulfing"
    return name[:32]

def export_to_json():
    """Publish one authoritative snapshot; legacy files are labeled mirrors.

    An IMMEDIATE reservation serializes capture/publication against clear and
    independent DB writers. No database changes are made by export itself.
    """
    warnings=[]
    with _write_connection() as conn:
        profile=_guard_profile(conn)
        state=_export_state(conn)
        now=datetime.now(timezone.utc).isoformat()
        setups=[dict(r) for r in conn.execute('SELECT * FROM setups ORDER BY fired_ts DESC,id DESC')]
        signals=[dict(r) for r in conn.execute('SELECT * FROM all_signals ORDER BY fired_ts DESC,id DESC LIMIT 10000')]
        counts={'setups':len(setups), 'signals':conn.execute('SELECT COUNT(*) FROM all_signals').fetchone()[0],
                'price_ticks':conn.execute('SELECT COUNT(*) FROM price_ticks').fetchone()[0]}
        analytics=_analytics_from_trades(setups, profile, generated_at=now)
        packet=seal_snapshot({'format':FORMAT,'format_version':FORMAT_VERSION,
            'export_id':uuid.uuid4().hex,'exported_at':now,'build_version':VERSION,
            'research_profile':profile,'history_id':state['history_id'],
            'clear_epoch':state['clear_epoch'],'state_revision':state['revision'],
            'source_counts':counts,'signals_truncated':counts['signals']>len(signals),
            'setups':setups,'signals':signals,'analytics':analytics})
        validate_snapshot(packet)
        bundle=DATA_DIR/'research_export.json'
        # Cap before replace too: never publish a file our reader cannot load.
        import json as _json
        from research_snapshot import MAX_SNAPSHOT_BYTES
        size=len(_json.dumps(packet,indent=2,ensure_ascii=True,allow_nan=False).encode('utf-8'))
        if size > MAX_SNAPSHOT_BYTES:
            raise ResearchExportError('Snapshot exceeds the 64 MiB reader limit')
        atomic_write_json(bundle,packet)
        common={'authoritative':False,'authoritative_bundle':str(bundle),
                'export_id':packet['export_id'],'exported_at':now,'research_profile':profile,
                'history_id':state['history_id'],'clear_epoch':state['clear_epoch'],
                'state_revision':state['revision']}
        mirrors=[(DATA_DIR/'setups_export.json',{**common,'total':len(setups),'setups':setups}),
                 (DATA_DIR/'signals_export.json',{**common,'total':len(signals),
                    'source_total':counts['signals'],'truncated':packet['signals_truncated'],'signals':signals}),
                 (DATA_DIR/'analytics_export.json',{**analytics,**common})]
        for path,payload in mirrors:
            try:
                atomic_write_json(path,payload)
            except Exception as exc:
                warning=_warn_optional_publication('research-export-mirror-'+path.name,
                    f'{path.name} compatibility mirror failed: ', error=exc)
                warnings.append(warning)
    print(f'[DB] Authoritative JSON snapshot → {bundle}')
    return {'bundle':{'path':str(bundle),'export_id':packet['export_id'],
                      'checksum_sha256':packet['checksum_sha256'],'authoritative':True},
            'setups':{'path':str(DATA_DIR/'setups_export.json'),'count':len(setups),'authoritative':False},
            'signals':{'path':str(DATA_DIR/'signals_export.json'),'count':len(signals),'authoritative':False},
            'warnings':warnings}


def read_research_export():
    """Validate a saved snapshot at this DB read transaction, not as a live feed."""
    with _read_connection() as conn:
        profile=_guard_profile(conn)
        state=_export_state(conn)
        packet=read_snapshot_file(DATA_DIR/'research_export.json')
        if packet['research_profile'] != profile or packet['history_id'] != state['history_id']:
            raise ResearchExportError('Snapshot belongs to a different database/account/symbol history')
        if packet['clear_epoch'] != state['clear_epoch']:
            raise ResearchExportError('Snapshot predates a research clear; regenerate it')
        if packet['state_revision'] > state['revision']:
            raise ResearchExportError('Snapshot is ahead of this database; possible rollback or replacement')
        try:
            expected=_analytics_from_trades(packet['setups'],profile,generated_at=packet['exported_at'])
        except (KeyError, TypeError, ValueError, ArithmeticError) as exc:
            raise ResearchExportError('Snapshot setup rows are not valid analytics input') from exc
        if packet['analytics'] != expected:
            raise ResearchExportError('Snapshot analytics contradict the exported setup rows')
        return {'snapshot':packet,'validation':{
            'status':'MATCHES_STORED_REVISION' if packet['state_revision']==state['revision'] else 'HISTORICAL_SNAPSHOT',
            'database_revision':state['revision'],'snapshot_revision':packet['state_revision'],
            'validated_at':datetime.now(timezone.utc).isoformat(),'live_market_evidence':False}}

def auto_export_json():
    try: export_to_json()
    except Exception as e: print(f"[DB] Export error: {e}")

def get_db_stats():
    with _read_connection() as conn:
        profile = _guard_profile(conn)
        research_state = _export_state(conn)
        total   = conn.execute("SELECT COUNT(*) FROM setups").fetchone()[0]
        pending = conn.execute("SELECT COUNT(*) FROM setups WHERE outcome='pending'").fetchone()[0]
        wins    = conn.execute("SELECT COUNT(*) FROM setups WHERE outcome='win'").fetchone()[0]
        losses  = conn.execute("SELECT COUNT(*) FROM setups WHERE outcome='loss'").fetchone()[0]
        sigs    = conn.execute("SELECT COUNT(*) FROM all_signals").fetchone()[0]
        errors = conn.execute("SELECT COUNT(*) FROM setups WHERE outcome='error'").fetchone()[0]
        expired = conn.execute("SELECT COUNT(*) FROM setups WHERE outcome='expired'").fetchone()[0]
        tick_basis = {r['time_basis']:r['n'] for r in conn.execute("SELECT time_basis,COUNT(*) n FROM price_ticks GROUP BY time_basis")}
    return {"research_profile":profile,"research_state":research_state,"total":total,"pending":pending,"wins":wins,"losses":losses,"all_signals":sigs,"errors":errors,"expired":expired,"tick_time_basis":tick_basis,"db_path":str(DB_PATH)}


def _backup_snapshot() -> Path:
    """Caller holds _lock; clear also holds a SQLite writer reservation.

    A separate read connection avoids backing up a connection with an open
    write transaction. During clear, other writers cannot cross this snapshot.
    """
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    target = DATA_DIR / f"scanner_backup_{stamp}_{uuid.uuid4().hex}.db"
    with managed_sqlite_connection(get_conn()) as source:
        target = publish_sqlite_backup(source, target)
    _prune_database_backups(protected=target)
    return target


def backup_database() -> Path:
    # Serialize cooperating backup/clear operations and freeze DB writers across
    # capture and retention. The actual copy uses a separate committed reader.
    with _write_connection():
        target = _backup_snapshot()
    return target


def _backup_retention() -> int:
    raw = os.environ.get("XAUUSD_BACKUP_RETENTION", str(DEFAULT_BACKUP_RETENTION))
    try:
        return max(1, min(100, int(raw)))
    except (TypeError, ValueError):
        return DEFAULT_BACKUP_RETENTION


def _prune_database_backups(*, protected=None) -> list[str]:
    """Retain the just-published recovery copy regardless of older file mtimes.

    Skip symlinks/directories and race-disappeared files. Failure to delete an
    old copy is a retention warning, not a failure of the valid new backup.
    """
    root = DATA_DIR.resolve()
    protected = None if protected is None else Path(protected).absolute()
    candidates = []
    for path in root.glob("scanner_backup_*.db"):
        try:
            info = path.lstat()
            if stat.S_ISREG(info.st_mode):
                candidates.append((path, info.st_mtime_ns))
        except FileNotFoundError:
            continue
        except OSError as exc:
            _warn_optional_publication('backup-retention-stat', 'Could not inspect old backup for retention: ', error=exc)
    if protected is not None and not any(path == protected for path, _ in candidates):
        raise RuntimeError("Published recovery backup is unavailable; retention aborted")
    candidates.sort(key=lambda item: (item[0] == protected, item[1], item[0].name), reverse=True)
    removed = []
    for path, _ in candidates[_backup_retention():]:
        try:
            path.unlink()
        except FileNotFoundError:
            continue
        except OSError as exc:
            _warn_optional_publication('backup-retention-unlink', 'Old backup retention failed; valid new copy retained: ', error=exc)
        else:
            removed.append(str(path))
    return removed


def clear_research_data() -> dict:
    """Reserve writers before backup, then delete exactly the backed-up state."""
    with _write_connection() as conn:
        backup = _backup_snapshot()
        for table in ("setups", "all_signals", "price_ticks"):
            conn.execute(f"DELETE FROM {table}")
        conn.execute('UPDATE research_export_state SET clear_epoch=clear_epoch+1, revision=revision+1 WHERE id=1')
        conn.execute("DELETE FROM sqlite_sequence WHERE name IN (?,?,?)",
                     ("setups", "all_signals", "price_ticks"))
        state = _export_state(conn)
    return {"backup_path": str(backup),"exports_invalidated":True,
            "clear_epoch":state["clear_epoch"],"history_id":state["history_id"]}


def get_signals(limit=200, timeframe=''):
    if isinstance(limit, bool) or not isinstance(limit, Integral) or not 1 <= limit <= 1000:
        raise ValueError("Signal limit must be an integer in 1..1000")
    from signal_lifecycle import TIMEFRAME_SECONDS
    if timeframe and timeframe not in TIMEFRAME_SECONDS:
        raise ValueError("Unsupported timeframe")
    with _read_connection() as conn:
        profile = _guard_profile(conn)
        if timeframe:
            rows = conn.execute('SELECT * FROM all_signals WHERE timeframe=? ORDER BY fired_ts DESC LIMIT ?', (timeframe, int(limit)))
        else:
            rows = conn.execute('SELECT * FROM all_signals ORDER BY fired_ts DESC LIMIT ?', (int(limit),))
        return {'research_profile': profile, 'signals': [dict(r) for r in rows]}
