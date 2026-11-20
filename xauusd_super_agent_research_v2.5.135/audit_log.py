"""Append-only JSONL event log for reproducible signal lineage."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from build_info import VERSION

_LOCK_GUARD = threading.Lock()
_PATH_LOCKS: dict[str, threading.Lock] = {}


def _thread_lock(path):
    with _LOCK_GUARD:
        return _PATH_LOCKS.setdefault(os.path.normcase(str(path.resolve())), threading.Lock())


def _unique_keys(pairs):
    record = {}
    for key, value in pairs:
        if key in record:
            raise ValueError(f"Duplicate JSON key: {key}")
        record[key] = value
    return record


@contextmanager
def _cross_process_lock(path: Path):
    """Serialize a hash-chain update across independent processes."""
    lock_path = path.with_name(f".{path.name}.lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+b") as handle:
        if os.name == "nt":
            import msvcrt

            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


class AuditLogger:
    def __init__(self, path: str | Path = "data/audit_events.jsonl",
                 rule_version: str = f"super-agent-{VERSION}"):
        self.path = Path(path).resolve()
        self.rule_version = rule_version
        self._lock = _thread_lock(self.path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._last_hash = self.verify(self.path)["last_hash"]

    @staticmethod
    def verify(path: str | Path) -> dict[str, Any]:
        """Verify one writer-locked snapshot, never an in-flight append."""
        path = Path(path).resolve()
        with _thread_lock(path), _cross_process_lock(path):
            return AuditLogger._read_unlocked(path)[1]

    @staticmethod
    def read_verified(path: str | Path, *, expected_head=None) -> list[dict[str, Any]]:
        """Return the exact verified snapshot, optionally matching a trusted head."""
        path = Path(path).resolve()
        with _thread_lock(path), _cross_process_lock(path):
            rows, verification = AuditLogger._read_unlocked(path, include_records=True)
            if expected_head is not None and verification["last_hash"] != expected_head:
                raise ValueError("Audit head does not match the trusted checkpoint")
            return rows

    @staticmethod
    def _read_unlocked(path: Path, *, include_records=False):
        if not path.exists():
            return [], {"valid": True, "records": 0, "last_hash": None}
        previous = None
        records = 0
        rows = []
        delivery_ids = set()
        chain_started = False
        with path.open(encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    record = json.loads(line, object_pairs_hook=_unique_keys)
                except (json.JSONDecodeError, RecursionError) as exc:
                    raise ValueError(
                        f"Invalid audit JSON at line {line_number}"
                    ) from exc
                if not isinstance(record, dict):
                    raise ValueError(
                        f"Audit record must be an object at line {line_number}"
                    )
                if "delivery_id" in record:
                    delivery_id = record["delivery_id"]
                    if not isinstance(delivery_id, str) or not delivery_id.strip():
                        raise ValueError("Invalid audit delivery ID")
                    if delivery_id in delivery_ids:
                        raise ValueError("Duplicate audit delivery IDs")
                    delivery_ids.add(delivery_id)
                event_hash = record.get("event_hash")
                if not isinstance(event_hash, str):
                    raise ValueError(
                        f"Missing audit hash at line {line_number}"
                    )
                canonical = json.dumps(
                    {key: value for key, value in record.items() if key != "event_hash"},
                    sort_keys=True, default=str, allow_nan=False
                )
                expected = hashlib.sha256(canonical.encode()).hexdigest()
                if event_hash != expected:
                    raise ValueError(
                        f"Audit hash mismatch at line {line_number}"
                    )
                if "previous_event_hash" in record:
                    chain_started = True
                    if record["previous_event_hash"] != previous:
                        raise ValueError(
                            f"Audit chain mismatch at line {line_number}"
                        )
                elif chain_started:
                    raise ValueError(
                        f"Unchained audit record at line {line_number}"
                    )
                previous = event_hash
                records += 1
                if include_records:
                    rows.append(record)
        return rows, {"valid": True, "records": records, "last_hash": previous}

    def write(self, event_type: str, payload: dict[str, Any]) -> None:
        self._append(event_type, payload)

    def write_once(self, delivery_id, event_type, payload, *, rule_version=None):
        """Durable, idempotent delivery; a conflicting ID fails closed."""
        if not isinstance(delivery_id, str) or not delivery_id.strip():
            raise ValueError("delivery_id must be a non-empty string")
        return self._append(
            event_type, payload, delivery_id=delivery_id, rule_version=rule_version
        )

    def _append(self, event_type, payload, *, delivery_id=None, rule_version=None):
        if not isinstance(event_type, str) or not event_type.strip():
            raise ValueError("event_type must be a non-empty string")
        if not isinstance(payload, dict):
            raise ValueError("payload must be a dictionary")
        reserved = {
            "event_time_utc", "event_type", "rule_version", "event_hash",
            "previous_event_hash",
            "delivery_id",
        }
        overlap = reserved.intersection(payload)
        if overlap:
            raise ValueError(
                f"Audit payload cannot override reserved keys: {sorted(overlap)}"
            )
        rule = self.rule_version if rule_version is None else rule_version
        if not isinstance(rule, str) or not rule.strip():
            raise ValueError("rule_version must be a non-empty string")
        body = {"event_type": event_type, "rule_version": rule, **payload}
        if delivery_id is not None:
            body["delivery_id"] = delivery_id
        # Capture the existing JSON/default=str representation exactly once.
        # JSON coerces numeric mapping keys to strings; canonical ordering must
        # use those stored keys, not their original numeric order. Reuse this
        # detached tree for idempotency, hashing and storage so mutable caller
        # data and repeated __str__ calls cannot produce different packets.
        body_json = json.dumps(body, sort_keys=True, default=str, allow_nan=False)
        try:
            body = json.loads(body_json, object_pairs_hook=_unique_keys)
        except (ValueError, RecursionError) as exc:
            raise ValueError("Audit payload cannot be read back as JSON") from exc
        body_json = json.dumps(body, sort_keys=True, allow_nan=False)
        with self._lock, _cross_process_lock(self.path):
            # Refresh before each append so separate logger instances in the
            # same or another process do not fork the chain.
            rows, verification = self._read_unlocked(
                self.path, include_records=delivery_id is not None
            )
            self._last_hash = verification["last_hash"]
            if delivery_id is not None:
                matches = [row for row in rows if row.get("delivery_id") == delivery_id]
                if len(matches) > 1:
                    raise ValueError("Duplicate audit delivery IDs")
                if matches:
                    prior = {
                        key: value for key, value in matches[0].items()
                        if key not in {"event_time_utc", "previous_event_hash", "event_hash"}
                    }
                    if json.dumps(prior, sort_keys=True, allow_nan=False) != body_json:
                        raise ValueError("Audit delivery ID conflicts with another packet")
                    return matches[0]["event_hash"]
            record = {
                "event_time_utc": datetime.now(timezone.utc).isoformat(),
                "previous_event_hash": self._last_hash,
                **body,
            }
            canonical = json.dumps(
                record, sort_keys=True, allow_nan=False
            )
            record["event_hash"] = hashlib.sha256(
                canonical.encode()
            ).hexdigest()
            # A complete, valid last record need not have a trailing newline.
            # Preserve it and insert a separator rather than concatenate JSON.
            needs_separator = False
            if self.path.exists() and self.path.stat().st_size:
                with self.path.open("rb") as handle:
                    handle.seek(-1, os.SEEK_END)
                    needs_separator = handle.read(1) != b"\n"
            with self.path.open("a", encoding="utf-8") as handle:
                if needs_separator:
                    handle.write("\n")
                handle.write(
                    json.dumps(record, allow_nan=False) + "\n"
                )
                handle.flush()
                os.fsync(handle.fileno())
            self._last_hash = record["event_hash"]
            return record["event_hash"]

    def signal(self, pattern, *, data_timestamp, filter_context: dict,
               trade_plan: dict) -> None:
        self.write("signal_decision", {
            "data_timestamp": str(data_timestamp),
            "pattern": pattern.name,
            "pattern_type": pattern.ptype.value,
            "timeframe": pattern.timeframe,
            "side": pattern.signal,
            "raw_or_calibrated_confidence": pattern.confidence,
            "grade": getattr(pattern, "_grade", "?"),
            "entry": pattern.entry,
            "stop_loss": pattern.stop_loss,
            "take_profit": pattern.take_profit,
            "filter_context": filter_context,
            "trade_plan": trade_plan,
        })