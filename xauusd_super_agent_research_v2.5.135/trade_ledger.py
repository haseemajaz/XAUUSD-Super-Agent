"""SQLite record of candles, candle logic, signals, paper trades, and checks."""

from __future__ import annotations

from datetime import datetime, timezone
from contextlib import contextmanager
from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
import sqlite3
import threading
import uuid
import numpy as np

from candle_logic import candle_features
from sqlite_backup import publish_sqlite_backup
from sqlite_resources import cleanup_sqlite_connection, managed_sqlite_connection, note_sqlite_failure
from ledger_identity import (canonical_signal_id, resolve_signal_id, resolve_candle_id,
                             utc_stamp, stored_stamp, stamp_text, text, legacy_stored_stamp)
from build_info import VERSION
from runtime_identity import validate_identity_digest, require_fresh_tick
from research_statistics import finite_sum, finite_mean, stored_resolved_r

SCHEMA_VERSION = 3

# Scan-cycle journal ownership (v2.5.138 T3): mirrors the contract of
# database.py's journal — a staged cycle is reapable only when unowned,
# owned by this process, or past its heartbeat lease — but lives in the
# scanner's own store, which is deliberately isolated from the web
# research database.
LEDGER_PROCESS_OWNER = None  # set below, after imports


def _ledger_owner():
    global LEDGER_PROCESS_OWNER
    if LEDGER_PROCESS_OWNER is None:
        import os
        LEDGER_PROCESS_OWNER = f"pid{os.getpid()}-{uuid.uuid4().hex[:12]}"
    return LEDGER_PROCESS_OWNER


DEFAULT_CYCLE_LEASE_SECONDS = 300.0
# v2.5.153 Bundle C (audit F4): journal retention, mirrored with
# database.DEFAULT_JOURNAL_RETENTION_DAYS and the longest served
# window there (JOURNAL_WINDOWS, 30d). Tests pin the two equal;
# a prune in one store must never silently use a different
# retention or floor from the other.
DEFAULT_JOURNAL_RETENTION_DAYS = 90
JOURNAL_RETENTION_FLOOR_DAYS = 30
# Mirrors database.FUTURE_HEARTBEAT_CAP_SECONDS (v2.5.152 Bundle
# A, audit B-I3): a heartbeat more than a day ahead of the
# reader's clock is garbage from a forward-then-corrected clock,
# not a live peer, and must not wedge the cycle unreapable.
# Tests pin the two stores' caps equal.
FUTURE_HEARTBEAT_CAP_SECONDS = 86400.0


@dataclass(frozen=True)
class PaperAdmission:
    trade_id: int | None
    context: dict


@dataclass(frozen=True)
class PaperCheck:
    updated: bool
    event_types: tuple[str, ...] = ()


SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA synchronous=FULL;
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS candles (
  id INTEGER PRIMARY KEY,
  symbol TEXT NOT NULL, timeframe TEXT NOT NULL,
  open_time TEXT NOT NULL, close_time TEXT NOT NULL,
  open REAL, high REAL, low REAL, close REAL, volume REAL,
  body REAL, range REAL, upper_wick REAL, lower_wick REAL,
  bullish INTEGER, recorded_utc TEXT NOT NULL,
  UNIQUE(symbol, timeframe, open_time)
);
CREATE TABLE IF NOT EXISTS candle_logic (
  candle_id INTEGER NOT NULL, logic_name TEXT NOT NULL,
  matched INTEGER NOT NULL, score REAL, reason TEXT,
  PRIMARY KEY(candle_id, logic_name),
  FOREIGN KEY(candle_id) REFERENCES candles(id)
);
CREATE TABLE IF NOT EXISTS signals (
  signal_id TEXT PRIMARY KEY, created_utc TEXT NOT NULL,
  data_time TEXT, symbol TEXT, timeframe TEXT, pattern TEXT,
  side TEXT, confidence REAL, grade TEXT,
  entry REAL, stop_loss REAL, take_profit REAL,
  approved INTEGER, reason TEXT, context_json TEXT
);
CREATE TABLE IF NOT EXISTS trades (
  id INTEGER PRIMARY KEY, signal_id TEXT UNIQUE NOT NULL,
  status TEXT NOT NULL, side TEXT NOT NULL, symbol TEXT NOT NULL,
  timeframe TEXT, pattern TEXT, opened_utc TEXT NOT NULL,
  entry REAL, stop_loss REAL, take_profit REAL, lots REAL,
  risk_amount REAL, risk_pct REAL, session TEXT,
  current_price REAL, mfe_r REAL DEFAULT 0, mae_r REAL DEFAULT 0,
  closed_utc TEXT, exit_price REAL, pnl_r REAL, close_reason TEXT,
  FOREIGN KEY(signal_id) REFERENCES signals(signal_id)
);
CREATE TABLE IF NOT EXISTS trade_checks (
  id INTEGER PRIMARY KEY, trade_id INTEGER NOT NULL,
  checked_utc TEXT NOT NULL, price REAL, mfe_r REAL, mae_r REAL,
  action TEXT, details TEXT,
  FOREIGN KEY(trade_id) REFERENCES trades(id)
);
CREATE TABLE IF NOT EXISTS trade_events (
  trade_id INTEGER NOT NULL, event_type TEXT NOT NULL,
  created_utc TEXT NOT NULL, details TEXT,
  PRIMARY KEY(trade_id, event_type),
  FOREIGN KEY(trade_id) REFERENCES trades(id)
);
CREATE INDEX IF NOT EXISTS idx_trades_status ON trades(status);
CREATE INDEX IF NOT EXISTS idx_candles_tf_time ON candles(timeframe, open_time);
CREATE INDEX IF NOT EXISTS idx_signals_semantic_lookup ON signals(symbol,timeframe,pattern,side);
CREATE INDEX IF NOT EXISTS idx_candles_semantic_lookup ON candles(symbol,timeframe);
CREATE TABLE IF NOT EXISTS audit_outbox (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id TEXT UNIQUE NOT NULL, event_type TEXT NOT NULL,
  rule_version TEXT NOT NULL, payload_json TEXT NOT NULL,
  signal_id TEXT, trade_id INTEGER, created_utc TEXT NOT NULL,
  delivered_utc TEXT, audit_event_hash TEXT,
  FOREIGN KEY(signal_id) REFERENCES signals(signal_id),
  FOREIGN KEY(trade_id) REFERENCES trades(id)
);
CREATE INDEX IF NOT EXISTS idx_outbox_pending ON audit_outbox(delivered_utc,id);
CREATE TABLE IF NOT EXISTS runtime_profile (
  id INTEGER PRIMARY KEY CHECK(id=1),
  account_identity_sha256 TEXT NOT NULL, symbol TEXT NOT NULL,
  bound_utc TEXT NOT NULL, legacy_adoption INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS trade_quote_watermarks (
  trade_id INTEGER PRIMARY KEY, observed_utc TEXT NOT NULL, price REAL NOT NULL,
  FOREIGN KEY(trade_id) REFERENCES trades(id)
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
"""


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def _finite(value, field, *, positive=False, nonnegative=False):
    if isinstance(value, (bool, np.bool_)):
        raise ValueError(f"{field} must be numeric, not boolean")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be numeric") from exc
    if not math.isfinite(number):
        raise ValueError(f"{field} must be finite")
    if positive and number <= 0:
        raise ValueError(f"{field} must be positive")
    if nonnegative and number < 0:
        raise ValueError(f"{field} must be nonnegative")
    return number


def _stored_peak(value, field):
    """Native stored excursion only; legacy NULL defaults to zero."""
    value = 0 if value is None else value
    if type(value) not in (int, float):
        raise ValueError(field+' must be a native SQLite number')
    return _finite(value, field, nonnegative=True)


def _stored_geometry(row):
    """Validate native persisted executable levels, without coercing corrupt TEXT."""
    side = row['side']
    if side not in ('BUY', 'SELL'):
        raise ValueError('Invalid stored trade side')
    levels = []
    for key in ('entry', 'stop_loss', 'take_profit'):
        value = row[key]
        if type(value) not in (int, float):
            raise ValueError('Stored '+key+' must be a native SQLite number')
        levels.append(_finite(value, 'stored '+key, positive=True))
    entry, stop, target = levels
    if not (stop < entry < target if side == 'BUY' else target < entry < stop):
        raise ValueError('Invalid stored trade geometry')
    return side, entry, stop, target


def _stored_opening(value):
    """Legacy naive opening stamps explicitly mean UTC, never local time."""
    return legacy_stored_stamp(value, 'stored opening timestamp')


def _gross_price_mark(row, price, observed_at, processing_utc):
    """Validated gross mark in initial-risk units, shared by check and close."""
    side, entry, stop, _ = _stored_geometry(row)
    opened = _stored_opening(row['opened_utc'])
    mark_time = observed_at if observed_at is not None else _stored_opening(processing_utc)
    if mark_time < opened:
        raise ValueError('Price mark precedes stored trade opening')
    mark_r = ((price - entry) if side == 'BUY' else (entry - price)) / abs(entry - stop)
    if not math.isfinite(mark_r):
        raise ValueError('Gross executable price mark must be finite')
    return mark_r


def _peak_with_mark(peak, minimum):
    """Include the observation without churning relatively equivalent floats.

    Zero absolute tolerance preserves genuinely tiny nonzero observations.
    This is a lower bound, not authentication of historical supplied extrema.
    """
    if minimum > peak and not math.isclose(peak, minimum, rel_tol=1e-10, abs_tol=0.0):
        return minimum
    return peak


class LedgerUnavailableError(RuntimeError):
    """This ledger instance requires explicit restart/reopen and inspection."""


class TradeLedger:
    def __init__(self, path="data/super_agent.db"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._unusable_reason = None
        existed_before_open = self.path.exists() and self.path.stat().st_size > 0
        self.migration_backup_path = None
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        try:
            self.db.row_factory = sqlite3.Row
            current = int(
                self.db.execute("PRAGMA user_version").fetchone()[0]
            )
            self._check_initial_schema(current)
            # Connection/journal settings cannot be changed in a DDL transaction.
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.execute("BEGIN IMMEDIATE")
            # Recheck after acquiring the writer reservation, not from stale
            # pre-lock metadata. No other writer can cross backup and migration.
            current = int(self.db.execute("PRAGMA user_version").fetchone()[0])
            self._check_initial_schema(current)
            tables = self.db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
            if current < SCHEMA_VERSION and (existed_before_open or current > 0 or tables):
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                backup = self.path.with_name(
                    f"{self.path.stem}_pre_migration_v{current}_{stamp}_{uuid.uuid4().hex}"
                    f"{self.path.suffix or '.db'}"
                )
                # Main connection reserves writers; this independent reader
                # captures only the committed state, not pending migration DDL.
                with managed_sqlite_connection(sqlite3.connect(self.path)) as source:
                    backup = publish_sqlite_backup(source, backup)
                self.migration_backup_path = backup
            self._apply_schema()
            self._migrate()
            self.db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            self.db.commit()
        except BaseException as primary:
            cleanup_sqlite_connection(self.db, rollback=True, primary=primary)
            raise

    def _check_initial_schema(self, current):
        if current > SCHEMA_VERSION:
            raise RuntimeError(f"Ledger schema {current} is newer than supported {SCHEMA_VERSION}")
        tables = {row[0] for row in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if tables.intersection({"setups", "all_signals", "price_ticks", "research_profile", "research_export_state"}):
            raise RuntimeError("Web research database is not a paper ledger; select the correct isolated database")

    def _apply_schema(self):
        # executescript implicitly commits an existing transaction. Execute
        # complete individual statements so DDL/migrations/version commit together.
        settings = {"PRAGMA journal_mode=WAL;", "PRAGMA synchronous=FULL;", "PRAGMA foreign_keys=ON;"}
        pending = ""
        for character in SCHEMA:
            pending += character
            if character == ";" and sqlite3.complete_statement(pending):
                statement = pending.strip()
                if statement not in settings:
                    self.db.execute(statement)
                pending = ""
        if pending.strip():
            if not sqlite3.complete_statement(pending + ";"):
                raise ValueError("Incomplete paper ledger schema statement")
            self.db.execute(pending)

    def _migrate(self):
        columns = {
            row["name"] for row in self.db.execute("PRAGMA table_info(trades)")
        }
        additions = {
            "risk_amount": "REAL", "risk_pct": "REAL", "session": "TEXT",
        }
        for name, sql_type in additions.items():
            if name not in columns:
                self.db.execute(
                    f"ALTER TABLE trades ADD COLUMN {name} {sql_type}"
                )

    @property
    def unavailable_reason(self):
        """Read-only in-memory health; no SQL or permission restoration."""
        with self._lock:
            return self._unusable_reason

    def _ensure_usable(self):
        if self._unusable_reason is not None:
            raise LedgerUnavailableError(self._unusable_reason)

    @contextmanager
    def _usable_scope(self):
        with self._lock:
            self._ensure_usable()
            yield

    def _quarantine_connection(self, primary, reason):
        # Mark before native cleanup: a failed close cannot restore permission.
        self._unusable_reason = reason + '; restart/reopen the ledger and inspect persisted state before retrying'
        note_sqlite_failure(primary, 'connection quarantine', LedgerUnavailableError(self._unusable_reason))
        cleanup_sqlite_connection(self.db, primary=primary)

    def close(self):
        # Always permitted for cleanup/retry, including a quarantined instance.
        with self._lock:
            if self._unusable_reason is None:
                self._unusable_reason = 'Ledger has been closed; restart/reopen before further use'
            self.db.close()

    # --- Scan-cycle journal (v2.5.138 T3) --------------------------------
    # Same contract as database.py's journal (staged/committed markers,
    # owner + heartbeat lease recovery), kept in the scanner's own
    # store. Recovery annotates; it never rewrites ledger history.

    def begin_cycle(self, cycle_id=None, scan_count=0, owner=None):
        cid = str(cycle_id) if cycle_id else uuid.uuid4().hex
        now = utc_now()
        with self._usable_scope():
            self.db.execute(
                "INSERT OR IGNORE INTO scan_cycles(cycle_id,state,scan_count,started_utc,owner,heartbeat_utc) VALUES (?,?,?,?,?,?)",
                (cid, "staged", int(scan_count), now,
                 str(owner) if owner else _ledger_owner(), now))
            self.db.commit()
        return cid

    def heartbeat_cycle(self, cycle_id):
        with self._usable_scope():
            self.db.execute(
                "UPDATE scan_cycles SET heartbeat_utc=? WHERE cycle_id=? AND state='staged'",
                (utc_now(), str(cycle_id)))
            self.db.commit()

    def commit_cycle(self, cycle_id):
        """Same return contract as database.commit_cycle (v2.5.140 T3):
        'committed', 'committed_after_recovery' when a reaped cycle's
        owner finished after all, 'already_committed', or 'unknown'."""
        now = utc_now()
        cid = str(cycle_id)
        with self._usable_scope():
            cur = self.db.execute(
                "UPDATE scan_cycles SET state='committed',committed_utc=?,heartbeat_utc=? WHERE cycle_id=? AND state='staged'",
                (now, now, cid))
            if cur.rowcount:
                self.db.commit()
                return "committed"
            cur = self.db.execute(
                "UPDATE scan_cycles SET state='committed_after_recovery',committed_utc=?,heartbeat_utc=? WHERE cycle_id=? AND state='recovered_incomplete'",
                (now, now, cid))
            if cur.rowcount:
                self.db.commit()
                return "committed_after_recovery"
            row = self.db.execute(
                "SELECT state FROM scan_cycles WHERE cycle_id=?",
                (cid,)).fetchone()
            self.db.commit()
        if row is None:
            return "unknown"
        if row["state"] in ("committed", "committed_after_recovery"):
            return "already_committed"
        return row["state"]

    def cycle_state(self, cycle_id):
        with self._usable_scope():
            row = self.db.execute(
                "SELECT state FROM scan_cycles WHERE cycle_id=?",
                (str(cycle_id),)).fetchone()
        return row["state"] if row else None

    def recover_cycles(self, lease_seconds=DEFAULT_CYCLE_LEASE_SECONDS):
        """Reap staged cycles that are unowned, ours, or lease-expired.

        A live peer process's in-flight cycle (fresh heartbeat, other
        owner) is left untouched. A heartbeat more than
        FUTURE_HEARTBEAT_CAP_SECONDS ahead of this clock is garbage
        and reapable (B-I3), exactly as in database.recover_cycles.
        Idempotent; returns the reap count."""
        import time as _time
        now = _time.time()
        with self._usable_scope():
            rows = self.db.execute(
                "SELECT cycle_id,owner,heartbeat_utc,started_utc FROM scan_cycles WHERE state='staged'"
            ).fetchall()
            reapable = []
            for row in rows:
                owner = row["owner"] or ""
                if owner in ("", _ledger_owner()):
                    reapable.append(row["cycle_id"])
                    continue
                stamp = None
                for value in (row["heartbeat_utc"], row["started_utc"]):
                    try:
                        stamp = datetime.fromisoformat(str(value)).timestamp()
                        break
                    except (TypeError, ValueError):
                        continue
                if (stamp is None
                        or now - stamp > float(lease_seconds)
                        or stamp - now
                        > FUTURE_HEARTBEAT_CAP_SECONDS):
                    reapable.append(row["cycle_id"])
            if not reapable:
                return 0
            cur = self.db.execute(
                "UPDATE scan_cycles SET state='recovered_incomplete' WHERE state='staged' AND cycle_id IN (%s)"
                % ",".join("?" * len(reapable)), reapable)
            self.db.commit()
            return cur.rowcount

    def prune_cycles(self, retention_days=DEFAULT_JOURNAL_RETENTION_DAYS,
                     now=None):
        """Opt-in retention prune of this ledger's journal (v2.5.153
        Bundle C, audit F4) — the same rules as
        database.prune_scan_cycles, mirrored so the two journal
        stores never drift apart: only terminal-state rows
        (committed, committed_after_recovery, recovered_incomplete)
        whose start stamp parses strictly and lies before the
        cutoff are deleted. The cutoff is now minus the effective
        retention — the requested days floored at
        JOURNAL_RETENTION_FLOOR_DAYS (the longest served window),
        so no row inside any served window is ever deleted. Never
        deleted, whatever their age: staged rows (a cycle in flight,
        or one awaiting its recovery annotation — the prune must
        not do the recovery pass's job, and a live annotation
        survives it), future-dated rows, and unparseable rows (no
        instant, so no proof they are outside the windows).
        Returns the same report dict as database.prune_scan_cycles
        — deleted, retained and skipped counts, the requested and
        effective retention, and the cutoff — so the prune is
        observable, never silent. Nothing runs automatically.
        """
        from datetime import timedelta as _timedelta
        if (isinstance(retention_days, bool)
                or not isinstance(retention_days, int)
                or retention_days < 1):
            raise ValueError(
                "retention_days must be a whole number of days >= 1, "
                f"got {retention_days!r}")
        moment = now or datetime.now(timezone.utc)
        if moment.tzinfo is None:
            raise ValueError("prune now must carry a timezone")
        effective_days = max(retention_days,
                             JOURNAL_RETENTION_FLOOR_DAYS)
        cutoff = moment - _timedelta(days=effective_days)
        with self._usable_scope():
            rows = self.db.execute(
                "SELECT cycle_id,state,started_utc FROM scan_cycles"
            ).fetchall()
            delete = []
            skipped_staged = skipped_bad = 0
            for row in rows:
                if row["state"] == "staged":
                    skipped_staged += 1
                    continue
                try:
                    instant = stored_stamp(row["started_utc"],
                                           "journal timestamp")
                except (ValueError, TypeError, OverflowError):
                    instant = None
                if instant is None or instant > moment:
                    skipped_bad += 1
                    continue
                if instant < cutoff:
                    delete.append(row["cycle_id"])
            if delete:
                self.db.execute(
                    "DELETE FROM scan_cycles WHERE cycle_id IN (%s)"
                    % ",".join("?" * len(delete)), delete)
            self.db.commit()
            return {"deleted": len(delete),
                    "retained": len(rows) - len(delete),
                    "skipped_staged": skipped_staged,
                    "skipped_unparseable_or_future": skipped_bad,
                    "retention_days": effective_days,
                    "requested_retention_days": retention_days,
                    "cutoff_utc": cutoff.isoformat(),
                    "total": len(rows)}

    def bind_runtime_profile(self, identity, symbol, *, allow_legacy=False):
        identity = validate_identity_digest(identity)
        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("Runtime profile requires a symbol")
        if not isinstance(allow_legacy, bool):
            raise ValueError("allow_legacy must be boolean")
        with self._usable_scope(), self._admission_transaction():
            existing = self.db.execute("SELECT * FROM runtime_profile WHERE id=1").fetchone()
            if existing:
                if existing["account_identity_sha256"] != identity or existing["symbol"] != symbol:
                    raise ValueError("Runtime account or symbol does not match this ledger profile")
                return False
            history = any(self.db.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone()
                          for table in ("signals", "trades", "candles", "audit_outbox"))
            if history and not allow_legacy:
                raise ValueError("Unbound legacy history requires explicit profile adoption")
            if self.db.execute(
                "SELECT 1 FROM trades WHERE status='OPEN' AND symbol<>? LIMIT 1", (symbol,)
            ).fetchone():
                raise ValueError("Legacy open trades do not match the selected symbol")
            self.db.execute("INSERT INTO runtime_profile VALUES (1,?,?,?,?)",
                            (identity, symbol, utc_now(), int(history)))
            self._enqueue_audit("runtime_profile_bound", {
                "account_identity_sha256": identity, "symbol": symbol,
                "legacy_adoption": history, "decision_time_utc": utc_now(),
            })
            return True

    def get_runtime_profile(self):
        with self._usable_scope():
            row = self.db.execute("SELECT * FROM runtime_profile WHERE id=1").fetchone()
            return dict(row) if row is not None else None

    def _validate_runtime_context(self, symbol, context):
        profile = self.db.execute("SELECT * FROM runtime_profile WHERE id=1").fetchone()
        if profile is None:
            return
        supplied = context.get("runtime_profile") if isinstance(context, dict) else None
        if (
            not isinstance(supplied, dict)
            or supplied.get("account_identity_sha256") != profile["account_identity_sha256"]
            or supplied.get("symbol") != profile["symbol"]
            or symbol != profile["symbol"]
        ):
            raise ValueError("Signal requires matching runtime account/symbol profile context")

    @staticmethod
    def _observation_stamp(observed_at):
        if observed_at is None:
            return None
        if not isinstance(observed_at, datetime) or observed_at.utcoffset() is None:
            raise ValueError("Quote observation must be a timezone-aware datetime")
        if getattr(observed_at, "nanosecond", 0):
            raise ValueError("Quote observations require microsecond resolution or coarser")
        return observed_at.astimezone(timezone.utc)

    def _quote_ready(self, trade_id, observed_at, price):
        row = self.db.execute(
            "SELECT status FROM trades WHERE id=?", (trade_id,)
        ).fetchone()
        if row is None or row["status"] != "OPEN":
            return False
        watermark = self.db.execute(
            "SELECT * FROM trade_quote_watermarks WHERE trade_id=?", (trade_id,)
        ).fetchone()
        if watermark is None:
            return True
        if observed_at is None:
            raise ValueError("Timestamp-free mutation cannot override a tracked quote")
        previous = datetime.fromisoformat(watermark["observed_utc"])
        if previous.utcoffset() is None:
            raise ValueError("Stored quote watermark is not timezone-aware")
        if observed_at < previous:
            return False
        if observed_at == previous:
            if price != watermark["price"]:
                raise ValueError("Conflicting quote at the same observation timestamp")
            return False
        return True

    def _store_quote_watermark(self, trade_id, observed_at, price):
        if observed_at is not None:
            self.db.execute("""
              INSERT INTO trade_quote_watermarks VALUES (?,?,?)
              ON CONFLICT(trade_id) DO UPDATE SET
                observed_utc=excluded.observed_utc,price=excluded.price
            """, (trade_id, observed_at.isoformat(), price))

    def _enqueue_audit(self, event_type, payload, *, signal_id=None, trade_id=None):
        """Caller must be inside the same transaction as the state transition."""
        if not self.db.in_transaction:
            raise RuntimeError("Audit outbox enqueue requires a state transaction")
        self.db.execute("""
          INSERT INTO audit_outbox
            (event_id,event_type,rule_version,payload_json,signal_id,trade_id,created_utc)
          VALUES (?,?,?,?,?,?,?)
        """, (
            str(uuid.uuid4()), event_type, f"super-agent-{VERSION}",
            json.dumps(payload, default=str, allow_nan=False),
            signal_id, trade_id, utc_now(),
        ))

    def _queue_signal_decision(self, signal, pattern, plan, context, trade_id=None):
        def finite_or_unknown(value):
            try:
                value = float(value)
                return value if math.isfinite(value) else None
            except (TypeError, ValueError):
                return None
        trade_plan = {
            key: finite_or_unknown(getattr(plan, key, None))
            for key in ("entry", "stop_loss", "take_profit", "lots", "risk_amount", "risk_pct")
        }
        trade_plan.update(
            approved=plan.approved, reason=str(plan.reason),
            symbol=signal["symbol"], side=signal["side"], grade=signal["grade"],
        )
        if plan.approved:
            trade_plan.update(context["ledger_plan"])
            trade_plan["rr"] = abs(trade_plan["take_profit"] - trade_plan["entry"]) / abs(
                trade_plan["entry"] - trade_plan["stop_loss"]
            )
        else:
            trade_plan["rr"] = finite_or_unknown(getattr(plan, "rr", None))
        payload = {
            "signal_id": signal["signal_id"], "trade_id": trade_id,
            "decision_time_utc": utc_now(), "data_timestamp": signal["data_time"],
            "pattern": signal["pattern"],
            "pattern_type": str(getattr(getattr(pattern, "ptype", None), "value", "UNKNOWN")),
            "timeframe": signal["timeframe"], "side": signal["side"],
            "raw_or_calibrated_confidence": signal["confidence"], "grade": signal["grade"],
            "entry": signal["entry"], "stop_loss": signal["stop_loss"],
            "take_profit": signal["take_profit"],
            "filter_context": context, "trade_plan": trade_plan,
        }
        self._enqueue_audit(
            "signal_decision", payload, signal_id=signal["signal_id"], trade_id=trade_id
        )

    def _mark_outbox_delivered(self, event_id, event_hash):
        self.db.execute("""
          UPDATE audit_outbox SET delivered_utc=?,audit_event_hash=?
          WHERE event_id=? AND delivered_utc IS NULL
        """, (utc_now(), event_hash, event_id))

    def drain_audit_outbox(self, logger, *, limit=100):
        """Replay durable events with one logical append per delivery ID."""
        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
            raise ValueError("outbox limit must be a positive integer")
        with self._usable_scope(), self._admission_transaction():
            records = logger.read_verified(logger.path)
            receipts = {record["delivery_id"]: record for record in records if "delivery_id" in record}
            for row in self.db.execute(
                "SELECT * FROM audit_outbox WHERE delivered_utc IS NOT NULL"
            ):
                receipt = receipts.get(row["event_id"])
                if receipt is None or receipt["event_hash"] != row["audit_event_hash"]:
                    raise ValueError("Acknowledged audit evidence is missing or changed")
                body = {key: value for key, value in receipt.items() if key not in {
                    "event_time_utc", "previous_event_hash", "event_hash"
                }}
                expected = {
                    "event_type": row["event_type"], "rule_version": row["rule_version"],
                    "delivery_id": row["event_id"], **json.loads(row["payload_json"]),
                }
                if json.dumps(body, sort_keys=True, allow_nan=False) != json.dumps(
                    expected, sort_keys=True, allow_nan=False
                ):
                    raise ValueError("Acknowledged audit packet conflicts with outbox")
            pending = self.db.execute(
                "SELECT * FROM audit_outbox WHERE delivered_utc IS NULL ORDER BY id LIMIT ?",
                (limit,),
            ).fetchall()
            for row in pending:
                event_hash = logger.write_once(
                    row["event_id"], row["event_type"], json.loads(row["payload_json"]),
                    rule_version=row["rule_version"],
                )
                self._mark_outbox_delivered(row["event_id"], event_hash)
            return len(pending)

    def record_candle(self, symbol, timeframe, open_time, close_time,
                      row, evaluations):
        from signal_lifecycle import TIMEFRAME_SECONDS
        text(symbol, "candle symbol")
        if timeframe not in TIMEFRAME_SECONDS:
            raise ValueError("Unsupported candle timeframe")
        opened = utc_stamp(open_time, "candle open time")
        closed = utc_stamp(close_time, "candle close time")
        if closed <= opened:
            raise ValueError("Candle close time must follow open time")
        try:
            prices = {key: _finite(row[key], f"candle {key}", positive=True)
                      for key in ("Open", "High", "Low", "Close")}
            volume = _finite(row.get("Volume", 0), "candle volume", nonnegative=True)
        except (KeyError, AttributeError) as exc:
            raise ValueError("Candle requires an OHLC row") from exc
        f = candle_features(prices)
        logic = []
        names = set()
        try:
            for x in evaluations:
                name = text(x.name, "candle logic name")
                if name in names:
                    raise ValueError("Candle logic names must be unique")
                names.add(name)
                if not isinstance(x.matched, (bool, np.bool_)):
                    raise ValueError("Candle logic matched must be boolean")
                score = _finite(x.score, "candle logic score")
                if not 0 <= score <= 1:
                    raise ValueError("Candle logic score must be between 0 and 1")
                if not isinstance(x.reason, str):
                    raise ValueError("Candle logic reason must be text")
                logic.append({"logic_name": name, "matched": int(x.matched),
                              "score": score, "reason": x.reason})
        except (AttributeError, TypeError) as exc:
            raise ValueError("Candle evaluations must be a complete iterable of valid evaluations") from exc
        logic.sort(key=lambda x: x["logic_name"])
        values = {"close_time": stamp_text(closed), "open": f["open"],
                  "high": f["high"], "low": f["low"], "close": f["close"],
                  "volume": volume, "body": f["body"], "range": f["range"],
                  "upper_wick": f["upper_wick"], "lower_wick": f["lower_wick"],
                  "bullish": int(f["bullish"])}
        with self._usable_scope(), self._admission_transaction():
            profile = self.db.execute("SELECT symbol FROM runtime_profile WHERE id=1").fetchone()
            if profile is not None and profile["symbol"] != symbol:
                raise ValueError("Candle symbol does not match the runtime ledger profile")
            candle_id = resolve_candle_id(self.db, symbol, timeframe, opened)
            before = None
            old_logic = []
            if candle_id is not None:
                before = dict(self.db.execute("SELECT * FROM candles WHERE id=?", (candle_id,)).fetchone())
                old_logic = [dict(x) for x in self.db.execute(
                    "SELECT logic_name,matched,score,reason FROM candle_logic WHERE candle_id=? ORDER BY logic_name",
                    (candle_id,))]
                prior = {key: before[key] for key in values}
                prior["close_time"] = stamp_text(stored_stamp(prior["close_time"], "stored candle close time"))
                if stored_stamp(before["close_time"], "stored candle close time") <= opened:
                    raise ValueError("Stored candle close time does not follow its opening")
                if prior == values and old_logic == logic:
                    return candle_id
                assignments = ",".join(f'"{key}"=?' for key in values)
                self.db.execute(f"UPDATE candles SET {assignments},recorded_utc=? WHERE id=?",
                                (*values.values(), utc_now(), candle_id))
                self.db.execute("DELETE FROM candle_logic WHERE candle_id=?", (candle_id,))
            else:
                keys = ["symbol", "timeframe", "open_time", *values, "recorded_utc"]
                columns = ",".join(f'"{key}"' for key in keys)
                marks = ",".join("?" for _ in keys)
                cur = self.db.execute(f"INSERT INTO candles ({columns}) VALUES ({marks})",
                                     (symbol, timeframe, stamp_text(opened), *values.values(), utc_now()))
                candle_id = cur.lastrowid
            self.db.executemany("""INSERT INTO candle_logic
                (candle_id,logic_name,matched,score,reason) VALUES (?,?,?,?,?)""",
                [(candle_id,x["logic_name"],x["matched"],x["score"],x["reason"]) for x in logic])
            if before is not None:
                after = dict(self.db.execute("SELECT * FROM candles WHERE id=?", (candle_id,)).fetchone())
                self._enqueue_audit("candle_revision", {
                    "candle_id": candle_id, "symbol": symbol, "timeframe": timeframe,
                    "canonical_open_utc": stamp_text(opened), "before": before, "after": after,
                    "logic_before": old_logic, "logic_after": logic,
                    "revision_basis": "CALLER_SUPPLIED_CANDLE_AND_COMPLETE_LOGIC_SET",
                })
        return candle_id

    @staticmethod
    def make_signal_id(symbol, pattern) -> str:
        return canonical_signal_id(symbol, pattern)

    @staticmethod
    def _live_quote_snapshot(symbol, tick):
        stamp = TradeLedger._observation_stamp(require_fresh_tick(tick))
        if tick.get("symbol") != symbol:
            raise ValueError("Decision quote symbol does not match the signal")
        bid = _finite(tick.get("bid"), "decision bid", positive=True)
        ask = _finite(tick.get("ask"), "decision ask", positive=True)
        if ask < bid:
            raise ValueError("Decision quote is crossed")
        return {"symbol": symbol, "observed_utc": stamp.isoformat(),
                "bid": bid, "ask": ask, "policy": "BROKER_QUOTE_30S_V1"}

    def _live_admission_reason(self, signal, context, now):
        """Recheck persisted live evidence after acquiring the SQLite write lock.

        Unbound library records without quote metadata retain offline compatibility.
        A bound runtime profile always requires live evidence.
        """
        quote = context.get("ledger_live_quote")
        owned = self.db.execute("SELECT 1 FROM runtime_profile WHERE id=1").fetchone() is not None
        if quote is None:
            return "Pending live approval requires a fresh bound broker quote" if owned else None
        try:
            if not isinstance(quote, dict) or set(quote) != {"symbol", "observed_utc", "bid", "ask", "policy"}:
                raise ValueError("Invalid persisted decision quote")
            if quote["policy"] != "BROKER_QUOTE_30S_V1" or quote["symbol"] != signal["symbol"]:
                raise ValueError("Persisted decision quote policy/symbol mismatch")
            bid = _finite(quote["bid"], "decision bid", positive=True)
            ask = _finite(quote["ask"], "decision ask", positive=True)
            if ask < bid:
                raise ValueError("Persisted decision quote is crossed")
            stamp = datetime.fromisoformat(quote["observed_utc"])
            require_fresh_tick({"time": stamp}, as_of=now)
            from signal_lifecycle import TIMEFRAME_SECONDS, MAX_AGE_BARS
            timeframe = signal["timeframe"]
            if timeframe not in TIMEFRAME_SECONDS:
                raise ValueError("Unsupported live signal timeframe")
            data_time = datetime.fromisoformat(signal["data_time"])
            if data_time.utcoffset() is None:
                raise ValueError("Persisted live signal timestamp must be timezone-aware")
            age = (now - data_time.astimezone(timezone.utc)).total_seconds()
            if age < 0 or age > TIMEFRAME_SECONDS[timeframe] * MAX_AGE_BARS[timeframe]:
                raise ValueError("Persisted live signal timestamp is future-dated or expired")
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            return str(exc)
        return None

    def _deny_admission(self, signal, pattern, plan, context, reason):
        context["paper_admission"] = {"admitted": False, "reason": reason}
        self.db.execute("UPDATE signals SET context_json=? WHERE signal_id=?",
                        (json.dumps(context, allow_nan=False), signal["signal_id"]))
        self._queue_signal_decision(signal, pattern, plan, context)
        return PaperAdmission(None, context)

    def record_signal(self, symbol, pattern, plan, context, *, live_tick=None):
        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("symbol must be a non-empty string")
        if (
            not isinstance(pattern.timestamp, datetime)
            or pattern.timestamp.tzinfo is None
        ):
            raise ValueError("pattern timestamp must be timezone-aware")
        if pattern.signal not in {"BUY", "SELL"}:
            raise ValueError("paper-ledger signal must be BUY or SELL")
        confidence = _finite(pattern.confidence, "confidence")
        entry = _finite(pattern.entry, "entry", positive=True)
        stop = _finite(pattern.stop_loss, "stop_loss", positive=True)
        target = _finite(pattern.take_profit, "take_profit", positive=True)
        valid_geometry = (
            stop < entry < target
            if pattern.signal == "BUY"
            else target < entry < stop
        )
        if not valid_geometry:
            raise ValueError("signal contains invalid directional geometry")
        if not 0 <= confidence <= 100:
            raise ValueError("confidence must be between 0 and 100")
        if not isinstance(plan.approved, bool):
            raise ValueError("plan.approved must be boolean")
        if not isinstance(context, dict):
            raise ValueError("signal context must be a dictionary")
        if "ledger_plan" in context:
            raise ValueError("ledger_plan is reserved for the persisted approval snapshot")
        if "ledger_live_quote" in context:
            raise ValueError("ledger_live_quote is reserved for the persisted broker observation")
        context = {
            **context,
            "ledger_live_quote": self._live_quote_snapshot(symbol, live_tick) if live_tick is not None else None,
            "ledger_plan": self._plan_snapshot(symbol, pattern, plan)
            if plan.approved else None,
        }
        portfolio = context.get("portfolio_risk")
        blocked = not plan.approved or (
            "portfolio_risk" in context and (
                not isinstance(portfolio, dict) or portfolio.get("allowed") is not True
            )
        )
        if blocked:
            context["paper_admission"] = {
                "admitted": False, "reason": "Individual or preliminary portfolio decision blocked",
            }
        context_json = json.dumps(
            context, default=str, allow_nan=False
        )
        signal_id = self.make_signal_id(symbol, pattern)
        with self._usable_scope(), self._admission_transaction():
            self._validate_runtime_context(symbol, context)
            signal_id = resolve_signal_id(self.db, symbol, pattern)
            # Preserve the original decision/plan lineage once a trade exists.
            # Only pending signals may be explicitly re-decided by the upsert.
            if self.db.execute("SELECT 1 FROM trades WHERE signal_id=?", (signal_id,)).fetchone():
                return signal_id
            if plan.approved and self.db.execute("SELECT 1 FROM runtime_profile WHERE id=1").fetchone():
                if context["ledger_live_quote"] is None:
                    raise ValueError("Live-profile approvals require live_tick broker evidence")
            if context["ledger_live_quote"] is not None:
                quote = context["ledger_live_quote"]
                require_fresh_tick({"time": datetime.fromisoformat(quote["observed_utc"])})
            self.db.execute("""
              INSERT INTO signals
              (signal_id,created_utc,data_time,symbol,timeframe,pattern,side,
               confidence,grade,entry,stop_loss,take_profit,approved,reason,context_json)
              VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
              ON CONFLICT(signal_id) DO UPDATE SET
                created_utc=excluded.created_utc,
                data_time=excluded.data_time,
                symbol=excluded.symbol,
                timeframe=excluded.timeframe,
                pattern=excluded.pattern,
                side=excluded.side,
                confidence=excluded.confidence,
                grade=excluded.grade,
                entry=excluded.entry,
                stop_loss=excluded.stop_loss,
                take_profit=excluded.take_profit,
                approved=excluded.approved,
                reason=excluded.reason,
                context_json=excluded.context_json
            """, (
                signal_id, utc_now(), stamp_text(pattern.timestamp), symbol,
                pattern.timeframe, pattern.name, pattern.signal,
                confidence, getattr(pattern, "_grade", "?"),
                entry, stop, target, int(plan.approved), str(plan.reason),
                context_json,
            ))
            if blocked:
                signal = self.db.execute(
                    "SELECT * FROM signals WHERE signal_id=?", (signal_id,)
                ).fetchone()
                self._queue_signal_decision(signal, pattern, plan, context)
        return signal_id

    @staticmethod
    def _plan_snapshot(symbol, pattern, plan):
        if (
            getattr(plan, "symbol", symbol) != symbol
            or getattr(plan, "side", pattern.signal) != pattern.signal
        ):
            raise ValueError("Plan symbol/side does not match signal identity")
        snapshot = {"symbol": symbol, "side": pattern.signal}
        for name in ("entry", "stop_loss", "take_profit", "lots", "risk_amount", "risk_pct"):
            snapshot[name] = _finite(getattr(plan, name), f"plan {name}", positive=True)
        if snapshot["risk_pct"] > 100:
            raise ValueError("plan risk_pct cannot exceed 100")
        if not (
            snapshot["stop_loss"] < snapshot["entry"] < snapshot["take_profit"]
            if pattern.signal == "BUY"
            else snapshot["take_profit"] < snapshot["entry"] < snapshot["stop_loss"]
        ):
            raise ValueError("plan contains invalid directional geometry")
        return snapshot

    @contextmanager
    def _admission_transaction(self):
        # Caller holds the usable ledger scope. Never commit a caller-owned
        # native transaction, including event writes that previously used db.__exit__.
        self._ensure_usable()
        try:
            active = self.db.in_transaction
        except BaseException as primary:
            self._quarantine_connection(primary, 'Cannot inspect initial transaction state')
            raise
        if active:
            raise RuntimeError("Paper admission must own its SQLite transaction")
        phase = 'begin'
        try:
            self.db.execute("BEGIN IMMEDIATE")
            phase = 'body'
            yield
            phase = 'commit'
            self.db.commit()
            if self.db.in_transaction:
                raise LedgerUnavailableError('Commit returned with an active transaction')
        except BaseException as primary:
            # A commit exception can be after persistence: even verified rollback
            # cannot prove it did not commit. Require explicit reopen/inspection.
            uncertain = phase == 'commit'
            try:
                self.db.rollback()
            except BaseException as secondary:
                note_sqlite_failure(primary, 'rollback', secondary)
                uncertain = True
            try:
                if self.db.in_transaction:
                    note_sqlite_failure(primary, 'rollback state', RuntimeError('Transaction remains active'))
                    uncertain = True
            except BaseException as secondary:
                note_sqlite_failure(primary, 'transaction inspection', secondary)
                uncertain = True
            if uncertain:
                self._quarantine_connection(primary, 'Uncertain paper-ledger transaction outcome')
            raise

    def open_paper_trade(self, signal_id, symbol, pattern, plan, *, portfolio_guard=None):
        """Compatibility API returning only the admitted trade ID."""
        return self.admit_paper_trade(
            signal_id, symbol, pattern, plan, portfolio_guard=portfolio_guard
        ).trade_id

    def admit_paper_trade(self, signal_id, symbol, pattern, plan, *, portfolio_guard=None):
        """Return the final decision snapshot captured inside the transaction."""
        if not isinstance(plan.approved, bool):
            raise ValueError("plan.approved must be boolean")
        if not plan.approved:
            return PaperAdmission(None, {"paper_admission": {
                "admitted": False, "reason": "Individual plan blocked",
            }})
        snapshot = self._plan_snapshot(symbol, pattern, plan)
        entry = _finite(plan.entry, "plan entry", positive=True)
        stop = _finite(plan.stop_loss, "plan stop", positive=True)
        target = _finite(plan.take_profit, "plan target", positive=True)
        lots = _finite(plan.lots, "plan lots", positive=True)
        risk_amount = _finite(
            plan.risk_amount, "plan risk_amount", nonnegative=True
        )
        risk_pct = _finite(
            plan.risk_pct, "plan risk_pct", nonnegative=True
        )
        valid_geometry = (
            stop < entry < target
            if pattern.signal == "BUY"
            else target < entry < stop
        )
        if pattern.signal not in {"BUY", "SELL"} or not valid_geometry:
            raise ValueError("plan contains invalid directional geometry")
        from portfolio_risk import PortfolioRiskGuard, session_name
        guard = portfolio_guard if portfolio_guard is not None else PortfolioRiskGuard(self)
        if not isinstance(guard, PortfolioRiskGuard) or guard.ledger is not self:
            raise ValueError("Portfolio guard must use this ledger connection")
        with self._usable_scope(), self._admission_transaction():
            if signal_id != resolve_signal_id(self.db, symbol, pattern):
                raise ValueError("Paper trade identity does not match persisted signal")
            signal = self.db.execute(
                "SELECT * FROM signals WHERE signal_id=?", (signal_id,)
            ).fetchone()
            if signal is None or signal["approved"] != 1:
                return PaperAdmission(None, {"paper_admission": {
                    "admitted": False, "reason": "Persisted signal approval unavailable",
                }})
            if (
                signal["symbol"] != symbol
                or signal["side"] != pattern.signal
                or signal["timeframe"] != pattern.timeframe
                or signal["pattern"] != pattern.name
            ):
                raise ValueError("Paper trade identity does not match persisted signal")
            context = json.loads(signal["context_json"] or "{}")
            self._validate_runtime_context(symbol, context)
            if not isinstance(context, dict) or context.get("ledger_plan") is None:
                # Old pending approvals need an explicit re-decision, not
                # grandfathered opening with unbound sizing/levels.
                return PaperAdmission(None, {"paper_admission": {
                    "admitted": False, "reason": "Pending signal requires a fresh bound plan",
                }})
            if context["ledger_plan"] != snapshot:
                raise ValueError("Plan changed since persisted approval")
            # Repeated admission is a read-only no-op, not a new denial.
            # Closed trades also retain their original admission snapshot.
            if self.db.execute("SELECT 1 FROM trades WHERE signal_id=?", (signal_id,)).fetchone():
                return PaperAdmission(None, context)
            if "portfolio_risk" in context:
                portfolio = context["portfolio_risk"]
                if not isinstance(portfolio, dict) or portfolio.get("allowed") is not True:
                    return PaperAdmission(None, {**context, "paper_admission": {
                        "admitted": False, "reason": "Persisted portfolio decision blocked",
                    }})
            admitted_at = datetime.now(timezone.utc)
            live_reason = self._live_admission_reason(signal, context, admitted_at)
            if live_reason:
                return self._deny_admission(signal, pattern, plan, context, live_reason)
            decision = guard._evaluate(plan, admitted_at)
            context["portfolio_risk"] = asdict(decision)
            if not decision.allowed:
                return self._deny_admission(signal, pattern, plan, context, decision.reason)
            # Portfolio evaluation can be slow; recheck before the INSERT.
            final_now = datetime.now(timezone.utc)
            live_reason = self._live_admission_reason(signal, context, final_now)
            if live_reason:
                return self._deny_admission(signal, pattern, plan, context, live_reason)
            if session_name(final_now) != session_name(admitted_at) or final_now.date() != admitted_at.date():
                return self._deny_admission(signal, pattern, plan, context, "Admission crossed a portfolio session/day boundary; re-evaluate")
            admitted_at = final_now
            session = session_name(admitted_at)
            cur = self.db.execute("""
              INSERT OR IGNORE INTO trades
              (signal_id,status,side,symbol,timeframe,pattern,opened_utc,
               entry,stop_loss,take_profit,lots,risk_amount,risk_pct,session,
               current_price)
              VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                signal_id, "OPEN", pattern.signal, symbol, pattern.timeframe,
                pattern.name, admitted_at.isoformat(), entry, stop,
                target, lots, risk_amount, risk_pct,
                session, entry,
            ))
            trade_id = cur.lastrowid if cur.rowcount > 0 else None
            context["paper_admission"] = {
                "admitted": trade_id is not None,
                "trade_id": trade_id,
                "reason": decision.reason if trade_id is not None else "Signal already has a paper trade",
            }
            self.db.execute(
                "UPDATE signals SET context_json=? WHERE signal_id=?",
                (json.dumps(context, allow_nan=False), signal_id),
            )
            self._queue_signal_decision(signal, pattern, plan, context, trade_id)
            return PaperAdmission(trade_id, context)

    def open_trades(self):
        with self._usable_scope():
            return self.db.execute(
                "SELECT * FROM trades WHERE status='OPEN' ORDER BY id"
            ).fetchall()

    def update_check(self, trade_id, price, mfe_r, mae_r, action, details="", *, observed_at=None):
        """Legacy boolean API; does not implicitly create management events."""
        return self._record_check(trade_id, price, mfe_r, mae_r, action, details,
                                  observed_at=observed_at, management_events=False).updated

    def record_management_check(self, trade_id, price, mfe_r, mae_r, action, details="", *, observed_at=None):
        """Commit check, watermark and new advisory milestones as one unit."""
        return self._record_check(trade_id, price, mfe_r, mae_r, action, details,
                                  observed_at=observed_at, management_events=True)

    def _record_check(self, trade_id, price, mfe_r, mae_r, action, details, *, observed_at, management_events):
        price = _finite(price, "check price", positive=True)
        mfe_r = _finite(mfe_r, "check mfe_r", nonnegative=True)
        mae_r = _finite(mae_r, "check mae_r", nonnegative=True)
        if not isinstance(action, str) or not action.strip():
            raise ValueError("check action must be a non-empty string")
        observed_at = self._observation_stamp(observed_at)
        with self._usable_scope(), self._admission_transaction():
            if not self._quote_ready(trade_id, observed_at, price):
                return PaperCheck(False)
            prior = self.db.execute(
                "SELECT side,entry,stop_loss,take_profit,opened_utc,mfe_r,mae_r "
                "FROM trades WHERE id=? AND status='OPEN'", (trade_id,)
            ).fetchone()
            if prior is None:
                return PaperCheck(False)
            # Keep documented legacy NULL-as-zero compatibility, but do not
            # silently heal corrupt negative/text/nonfinite peaks with MAX.
            stored_mfe = _stored_peak(prior['mfe_r'], 'stored check mfe_r')
            stored_mae = _stored_peak(prior['mae_r'], 'stored check mae_r')
            checked_utc = utc_now()
            mark_r = _gross_price_mark(prior, price, observed_at, checked_utc)
            mfe_r = _peak_with_mark(max(stored_mfe, mfe_r), max(0.0, mark_r))
            mae_r = _peak_with_mark(max(stored_mae, mae_r), max(0.0, -mark_r))
            cur = self.db.execute("""
              UPDATE trades SET current_price=?,
                mfe_r=MAX(COALESCE(mfe_r,0),?),mae_r=MAX(COALESCE(mae_r,0),?)
              WHERE id=? AND status='OPEN'
            """, (price, mfe_r, mae_r, trade_id))
            if cur.rowcount <= 0:
                return PaperCheck(False)
            self._store_quote_watermark(trade_id, observed_at, price)
            peaks = self.db.execute(
                "SELECT mfe_r,mae_r FROM trades WHERE id=?", (trade_id,)
            ).fetchone()
            merged_mfe = _stored_peak(peaks['mfe_r'], 'merged check mfe_r')
            merged_mae = _stored_peak(peaks['mae_r'], 'merged check mae_r')
            self.db.execute("""
              INSERT INTO trade_checks
              (trade_id,checked_utc,price,mfe_r,mae_r,action,details)
              VALUES (?,?,?,?,?,?,?)
            """, (trade_id, checked_utc, price, merged_mfe, merged_mae, action, details))
            event_types = []
            if management_events:
                for threshold, event_type, description in (
                    (1., 'BREAKEVEN_ELIGIBLE', 'Price reached +1R; review stop according to fixed policy'),
                    (2., 'PARTIAL_2R_ELIGIBLE', 'Price reached +2R; review partial-exit policy'),
                ):
                    if merged_mfe >= threshold and self._insert_event_once(trade_id, event_type, description):
                        event_types.append(event_type)
            result = PaperCheck(True, tuple(event_types))
        # No successful acknowledgement escapes before commit completes.
        return result

    def close_trade(
        self, trade_id, status, exit_price, pnl_r, reason,
        mfe_r=None, mae_r=None, *, observed_at=None,
    ):
        """Persist a gross executable price mark, not arbitrary fee-adjusted P&L.

        Partial/manual exits are allowed; this does not prove a broker fill or
        horizon outcome. ERROR may retain corrupt source geometry and timestamps.
        """
        allowed = {"WIN", "LOSS", "EXPIRED", "ERROR"}
        if status not in allowed:
            raise ValueError(f"Unsupported close status: {status}")
        exit_price = _finite(
            exit_price, "exit_price", nonnegative=(status == "ERROR"),
            positive=(status != "ERROR"),
        )
        pnl_r = _finite(pnl_r, "pnl_r")
        if (
            (status == "WIN" and pnl_r <= 0)
            or (status == "LOSS" and pnl_r >= 0)
            or (status == "ERROR" and pnl_r != 0)
        ):
            raise ValueError("Close status contradicts its P&L")
        if mfe_r is not None:
            mfe_r = _finite(mfe_r, "mfe_r", nonnegative=True)
        if mae_r is not None:
            mae_r = _finite(mae_r, "mae_r", nonnegative=True)
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("close reason must be a non-empty string")
        observed_at = self._observation_stamp(observed_at)
        with self._usable_scope(), self._admission_transaction():
            if not self._quote_ready(trade_id, observed_at, exit_price):
                return False
            prior = self.db.execute(
                "SELECT side,entry,stop_loss,take_profit,opened_utc,mfe_r,mae_r "
                "FROM trades WHERE id=? AND status='OPEN'", (trade_id,)
            ).fetchone()
            if prior is None:
                return False
            closed_utc = utc_now()
            if status != 'ERROR':
                expected_r = _gross_price_mark(prior, exit_price, observed_at, closed_utc)
                if not math.isfinite(expected_r) or not math.isclose(
                    pnl_r, expected_r, rel_tol=1e-10, abs_tol=0.0
                ):
                    raise ValueError('Close P&L contradicts gross executable price mark')
                if ((status == 'WIN' and expected_r <= 0)
                        or (status == 'LOSS' and expected_r >= 0)):
                    raise ValueError('Close status contradicts executable price mark')
            final_peaks = {}
            audit_peaks = {}
            invalid_fields = []
            source_types = {}
            for key, incoming in (('mfe_r', mfe_r), ('mae_r', mae_r)):
                try:
                    stored = _stored_peak(prior[key], 'stored close '+key)
                except ValueError as error:
                    if status != 'ERROR':
                        raise ValueError('Corrupt stored excursion cannot close as '+status+': '+key) from error
                    # Preserve original SQLite evidence rather than inventing a
                    # repaired peak. Unknown audit values are explicit JSON null.
                    final_peaks[key] = prior[key]
                    audit_peaks[key] = None
                    invalid_fields.append(key)
                    source_types[key] = type(prior[key]).__name__
                else:
                    final_peaks[key] = max(stored, 0. if incoming is None else incoming)
                    if status != 'ERROR':
                        minimum = max(0.0, expected_r if key == 'mfe_r' else -expected_r)
                        final_peaks[key] = _peak_with_mark(final_peaks[key], minimum)
                    audit_peaks[key] = final_peaks[key]
            cur = self.db.execute("""
              UPDATE trades SET status=?,closed_utc=?,exit_price=?,pnl_r=?,
                close_reason=?,current_price=?,mfe_r=?,mae_r=?
              WHERE id=? AND status='OPEN'
            """, (status, closed_utc, exit_price, pnl_r, reason,
                  exit_price, final_peaks['mfe_r'], final_peaks['mae_r'], trade_id))
            if cur.rowcount > 0:
                self._store_quote_watermark(trade_id, observed_at, exit_price)
                row = self.db.execute("SELECT * FROM trades WHERE id=?", (trade_id,)).fetchone()
                payload = {
                    "signal_id": row["signal_id"], "trade_id": trade_id,
                    "decision_time_utc": row["closed_utc"], "status": status,
                    "exit_price": exit_price, "pnl_r": pnl_r, "reason": reason,
                    **audit_peaks,
                    "quote_observed_utc": observed_at.isoformat() if observed_at else None,
                }
                if invalid_fields:
                    payload.update(excursion_integrity='INVALID_STORED',
                                   invalid_excursion_fields=invalid_fields,
                                   source_excursion_types=source_types)
                self._enqueue_audit("paper_trade_closed", payload,
                                    signal_id=row["signal_id"], trade_id=trade_id)

        return cur.rowcount > 0

    def _insert_event_once(self, trade_id, event_type, details):
        """Caller owns the transaction; never nest a commit inside a check."""
        cur = self.db.execute("""
          INSERT OR IGNORE INTO trade_events
          (trade_id,event_type,created_utc,details)
          SELECT ?,?,?,? WHERE EXISTS
            (SELECT 1 FROM trades WHERE id=? AND status='OPEN')
        """, (trade_id, event_type, utc_now(), details, trade_id))
        return cur.rowcount > 0

    def add_event_once(self, trade_id, event_type, details):
        if not isinstance(event_type, str) or not event_type.strip():
            raise ValueError("event_type must be a non-empty string")
        with self._usable_scope(), self._admission_transaction():
            inserted = self._insert_event_once(trade_id, event_type, details)
        return inserted

    def summary(self):
        with self._usable_scope():
            # One SQLite statement owns the read snapshot for trades and both
            # counts. The left-join anchor supplies counts even with no trades.
            rows = self.db.execute("""
              SELECT t.id,t.status,t.pnl_r,
                (SELECT COUNT(*) FROM candles) candles,
                (SELECT COUNT(*) FROM candle_logic) logic_evaluations
              FROM (SELECT 1) anchor LEFT JOIN trades t ON 1=1
            """).fetchall()
            status = {}
            outcomes = []
            for row in rows:
                if row['id'] is None:
                    continue
                status[row['status']] = status.get(row['status'], 0) + 1
                if row['status'] in ('WIN', 'LOSS'):
                    outcomes.append(stored_resolved_r(row['status'], row['pnl_r']))
            total_r = finite_sum(outcomes)
            expectancy_r = finite_mean(outcomes) if outcomes else 0.0
            return {
                'trade_status': status,
                'completed': len(outcomes),
                'total_r': round(total_r, 4),
                'expectancy_r': round(expectancy_r, 4),
                'candles': rows[0]['candles'],
                'logic_evaluations': rows[0]['logic_evaluations'],
            }
