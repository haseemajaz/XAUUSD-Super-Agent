"""Persistent lifecycle tracking for Fibonacci/FVG zones.

Only state transitions are emitted as events, preventing duplicate alerts.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import math
import os
import uuid
import copy
import re
from research_geometry import real_number
from build_info import VERSION
from audit_log import _thread_lock, _cross_process_lock
from numbers import Integral
import app_paths
from app_paths import atomic_write_json


def _atomic_json(path, payload):
    atomic_write_json(path, payload)


STATE_SCHEMA = 3
EVENT_HISTORY_LIMIT = 500


def _path(path):
    path = Path(path)
    return (path if path.is_absolute() else app_paths.PROJECT_ROOT / path).resolve()


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate tracker JSON key: {key}")
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError(f"Non-finite tracker JSON value: {value}")


def _finite_json_float(value):
    # json.loads rejects NaN via parse_constant, but 1e400 is an ordinary
    # JSON number that otherwise silently becomes infinity.
    result=float(value)
    if not math.isfinite(result):raise ValueError("Non-finite tracker JSON number")
    return result


def _load(path, default):
    try:
        text = _path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return default
    # Permission/I/O errors and corrupt state must not erase lifecycle history.
    try:
        result = json.loads(text, object_pairs_hook=_unique_keys, parse_constant=_invalid_constant, parse_float=_finite_json_float)
    except RecursionError as exc:
        raise ValueError("Tracker state JSON nesting exceeds supported depth") from exc
    if not isinstance(result, dict) or not isinstance(result.get("zones"), dict) or not isinstance(result.get("event_history"), list):
        raise ValueError("Tracker state requires zones object and event_history list")
    version = result.get("schema_version", 1)
    if isinstance(version, bool) or not isinstance(version, Integral) or version not in {1, 2, STATE_SCHEMA}:
        raise ValueError("Unsupported tracker state schema")
    if version < STATE_SCHEMA and "publication" in result:
        raise ValueError("Tracker publication metadata cannot use a legacy schema header")
    if not all(isinstance(row, dict) for row in result["event_history"]):
        raise ValueError("Tracker history entries must be objects")
    if result.get("generated_utc") is not None:
        _timestamp(result["generated_utc"], "stored generation timestamp")
    return result


def _timestamp(value, label):
    # Identity/storage use datetime microseconds. Reject discarded fractional
    # precision rather than silently merge distinct formation timestamps.
    try:
        if isinstance(value,datetime):
            if getattr(value,"nanosecond",0):raise ValueError("Submicrosecond tracker time")
            stamp=value
        elif isinstance(value,str):
            for fraction in re.findall(r"[.,](\d+)",value):
                if any(char!="0" for char in fraction[6:]):raise ValueError("Submicrosecond tracker time")
            stamp=datetime.fromisoformat(value)
        else:raise ValueError("Tracker timestamps require datetime or ISO text")
        if stamp.utcoffset() is None:raise ValueError("Tracker timestamp must be timezone-aware")
        return stamp.astimezone(timezone.utc)
    except (ValueError,TypeError,OverflowError) as exc:
        raise ValueError(f"Invalid tracker {label}; aware ISO microsecond precision required") from exc


def _geometry(row):
    if not isinstance(row, dict) or not isinstance(row.get("type"),str) or row.get("type") not in {"BULLISH", "BEARISH"}:
        raise ValueError("Tracker zone requires BULLISH/BEARISH type")
    values = []
    for key in ("low", "high"):
        value=real_number(row.get(key),"Tracker zone "+key)
        if not math.isfinite(value) or value <= 0:
            raise ValueError("Tracker zone prices must be finite and positive")
        values.append(value)
    if values[0] >= values[1]:
        raise ValueError("Tracker zone low must be below high")
    return values


def _zone_id(timeframe, row):
    if not isinstance(timeframe, str) or not timeframe:
        raise ValueError("Tracker timeframe must be a non-empty string")
    low, high = _geometry(row)
    formed = _timestamp(row.get("formed_time"), "formation timestamp").isoformat()
    # Preserve exact binary source prices, not two-decimal presentation buckets.
    raw = json.dumps([timeframe, row["type"], formed, low.hex(), high.hex()], separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


def _validated_zones(previous):
    migrated = {}
    for old_id, row in previous["zones"].items():
        if not isinstance(row, dict) or row.get("id") != old_id:
            raise ValueError("Tracker zone key/id mismatch")
        candidate = {"type": row.get("direction"), "formed_time": row.get("formed_time"),
                     "low": row.get("low"), "high": row.get("high")}
        new_id = _zone_id(row.get("timeframe"), candidate)
        record = dict(row)
        if old_id != new_id:
            if previous.get("schema_version", 1) >= 2:
                raise ValueError("Tracker zone identity does not match geometry")
            record["legacy_id"] = old_id
        record["id"] = new_id
        missing = record.get("missing_cycles", 0)
        if isinstance(missing, bool) or not isinstance(missing, Integral) or missing < 0:
            raise ValueError("Tracker missing_cycles must be a nonnegative integer")
        if record.get("state") not in {"OPEN", "PARTIAL", "FILLED", "INVERTED", "EXPIRED"}:
            raise ValueError("Invalid tracker lifecycle state")
        if new_id in migrated:
            raise ValueError("Duplicate tracker zone geometry")
        migrated[new_id] = record
    return migrated


def _backup_legacy(path, suffix=".pre-v2518.bak"):
    if not path.exists():
        return
    before = path.read_bytes()
    backup = path.with_name(path.name + suffix)
    try:
        handle = backup.open("xb")
    except FileExistsError:
        if backup.read_bytes() != before:
            raise ValueError("Tracker migration backup differs; verified recovery required")
        return
    try:
        with handle:
            handle.write(before);handle.flush();os.fsync(handle.fileno())
    except BaseException as primary:
        app_paths._discard_temporary(backup, primary=primary)
        raise


def _state(row):
    if "inverted" in row and not isinstance(row["inverted"], bool):
        raise ValueError("Tracker inversion flag must be boolean")
    status=row.get("status")
    if status is not None and not isinstance(status,str):raise ValueError("Tracker status must be text")
    if row.get("inverted"):
        return "INVERTED"
    return (status or "OPEN").upper()


def _incoming_packet(packet,timestamp):
    payload=packet.to_dict() if hasattr(packet,"to_dict") else (packet if packet is not None else {})
    if not isinstance(payload,dict) or not isinstance(payload.get("timeframes",{}),dict):
        raise ValueError("Tracker packet requires a timeframes object")
    frames={};ids=set();now=_timestamp(timestamp,"evaluation timestamp")
    for timeframe,source in payload.get("timeframes",{}).items():
        if not isinstance(timeframe,str) or not timeframe:
            raise ValueError("Tracker timeframe must be a non-empty string")
        if not isinstance(source,dict) or "fair_value_gaps" not in source or not isinstance(source["fair_value_gaps"],list):
            raise ValueError("Observed tracker timeframe requires an explicit fair_value_gaps list")
        rows=[]
        for row in source["fair_value_gaps"]:
            if not isinstance(row,dict):raise ValueError("Tracker zones must be objects")
            low,high=_geometry(row)
            formed=_timestamp(row.get("formed_time"),"formation timestamp")
            if formed>now:raise ValueError("Tracker zone formation is in the future")
            state=_state(row)
            if state not in {"OPEN","PARTIAL","FILLED","INVERTED"}:raise ValueError("Invalid incoming tracker lifecycle state")
            owned={"type":row["type"],"low":low,"high":high,"formed_time":formed.isoformat(),
                   "status":state,"inverted":row.get("inverted",False)}
            for key in ("quality_score","fill_pct"):
                value=row.get(key)
                if value is not None:
                    value=real_number(value,"Tracker "+key)
                    if not 0<=value<=100:raise ValueError("Tracker "+key+" must be within [0,100]")
                owned[key]=value
            touches=row.get("touch_count")
            if touches is not None and (isinstance(touches,bool) or not isinstance(touches,Integral) or touches<0):
                raise ValueError("Tracker touch_count must be a nonnegative integer")
            owned["touch_count"]=int(touches) if touches is not None else None
            freshness=row.get("freshness")
            if freshness is not None and not isinstance(freshness,str):raise ValueError("Tracker freshness must be text")
            owned["freshness"]=freshness
            direction=row.get("inversion_direction")
            if direction is not None and (not isinstance(direction,str) or direction not in {"BULLISH","BEARISH"}):raise ValueError("Invalid tracker inversion direction")
            owned["inversion_direction"]=direction
            zone_id=_zone_id(timeframe,owned)
            if zone_id in ids:raise ValueError("Duplicate zone in tracker packet")
            ids.add(zone_id);rows.append(owned)
        frames[timeframe]={"fair_value_gaps":rows}
    result={"timeframes":frames}
    # No stringifying arbitrary consumed objects or NumPy/Decimal values.
    json.dumps(result,allow_nan=False)
    return result


def _update_locked(packet, state_path="data/fib_fvg_zone_state.json",
                        events_path="data/latest_fib_fvg_events.json",
                        expire_after_cycles=6, now=None, *, audit_logger=None):
    if isinstance(expire_after_cycles, bool) or not isinstance(expire_after_cycles, Integral) or expire_after_cycles <= 0:
        raise ValueError("expire_after_cycles must be a positive integer")
    timestamp = _timestamp(now if now is not None else datetime.now(timezone.utc), "evaluation timestamp").isoformat()
    payload=_incoming_packet(packet,timestamp)
    state_path, events_path = _path(state_path), _path(events_path)
    if state_path == events_path:
        raise ValueError("Tracker state and event paths must be different")
    previous=_load(state_path,{"schema_version":2,"zones":{},"event_history":[]})
    if previous.get("generated_utc") is not None and _timestamp(timestamp, "evaluation timestamp") < _timestamp(previous["generated_utc"], "stored generation timestamp"):
        raise ValueError("Tracker evaluation clock precedes committed state")
    zones=_validated_zones(previous)
    publication = _prepare_publication(previous, audit_logger)
    recovered = []
    if previous.get("schema_version", 1) == STATE_SCHEMA:
        recovered = [copy.deepcopy(item["payload"]) for item in publication["pending"]]
        previous["publication"] = publication
        previous = _publish_pending(previous, state_path, events_path, audit_logger)
        publication = previous["publication"]
    history=list(previous["event_history"])
    current_ids=set();events=[]

    for timeframe,timeframe_row in payload.get("timeframes", {}).items():
        if not isinstance(timeframe_row, dict) or not isinstance(timeframe_row.get("fair_value_gaps", []), list):
            raise ValueError("Tracker timeframe requires a fair_value_gaps list")
        for row in timeframe_row.get("fair_value_gaps", []):
            if not isinstance(row, dict) or _timestamp(row.get("formed_time"), "formation timestamp") > _timestamp(timestamp, "evaluation timestamp"):
                raise ValueError("Tracker zone formation is in the future")
            zone_id=_zone_id(timeframe,row)
            if zone_id in current_ids:
                raise ValueError("Duplicate zone in tracker packet")
            current_ids.add(zone_id)
            new_state=_state(row);old=zones.get(zone_id)
            if new_state not in {"OPEN", "PARTIAL", "FILLED", "INVERTED"}:
                raise ValueError("Invalid incoming tracker lifecycle state")
            record={
                "id":zone_id,"timeframe":timeframe,"direction":row.get("type"),
                "low":row.get("low"),"high":row.get("high"),
                "formed_time":row.get("formed_time"),"state":new_state,
                "quality_score":row.get("quality_score"),
                "freshness":row.get("freshness"),"touch_count":row.get("touch_count"),
                "fill_pct":row.get("fill_pct"),
                "inversion_direction":row.get("inversion_direction"),
                **({"legacy_id": old["legacy_id"]} if old and "legacy_id" in old else {}),
                "first_seen_utc":old.get("first_seen_utc") if old else timestamp,
                "last_seen_utc":timestamp,"missing_cycles":0,
            }
            if old is None:
                event_type="NEW_ZONE"
            elif old.get("state")!=new_state:
                event_type=f"{old.get('state','UNKNOWN')}_TO_{new_state}"
            else:
                event_type=None
            if event_type:
                event={"event":event_type,"time_utc":timestamp,**record}
                item = _queue_event(event)
                publication["pending"].append(item)
                events.append(item["payload"]);history.append(item["payload"])
            zones[zone_id]=record

    for zone_id,record in list(zones.items()):
        # Missing timeframe means missing evidence, not observed zone absence.
        if record.get("timeframe") not in payload.get("timeframes", {}):
            continue
        if zone_id in current_ids or record.get("state")=="EXPIRED":
            continue
        record["missing_cycles"]=int(record.get("missing_cycles") or 0)+1
        if record["missing_cycles"]>=expire_after_cycles:
            old_state=record.get("state")
            record["state"]="EXPIRED";record["last_seen_utc"]=timestamp
            event={"event":f"{old_state}_TO_EXPIRED","time_utc":timestamp,**record}
            item = _queue_event(event)
            publication["pending"].append(item)
            events.append(item["payload"]);history.append(item["payload"])
        zones[zone_id]=record

    state={
        "schema_version":STATE_SCHEMA,
        "generated_utc":timestamp,
        "active_count":sum(row.get("state")!="EXPIRED" for row in zones.values()),
        "current_observed_active_count":sum(zone_id in current_ids and row.get("state")!="EXPIRED" for zone_id, row in zones.items()),
        "observed_timeframes":sorted(payload.get("timeframes", {})),
        "unobserved_timeframes":sorted({row["timeframe"] for row in zones.values()} - set(payload.get("timeframes", {}))),
        "zones":zones,"event_history":history[-EVENT_HISTORY_LIMIT:],
        "publication":publication,
    }
    latest={"generated_utc":timestamp,"event_count":len(recovered)+len(events),"events":recovered+events}
    publication["last_batch"] = copy.deepcopy(latest)
    # Validate both documents before writing either. This is not a two-file commit.
    json.dumps(state, allow_nan=False);json.dumps(latest, allow_nan=False)
    if previous.get("schema_version", 1) == 1:
        _backup_legacy(state_path)
    if previous.get("schema_version", 1) < STATE_SCHEMA:
        _backup_legacy(state_path, ".pre-v2520.bak")
    _atomic_json(state_path,state)
    state = _publish_pending(state, state_path, events_path, audit_logger)
    return _public_snapshot(state, latest, len(recovered))

_PACKET_KEYS = {"delivery_id", "event_type", "rule_version", "payload", "packet_sha256"}


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _packet_hash(item):
    return hashlib.sha256(_canonical({key: item[key] for key in ("delivery_id", "event_type", "rule_version", "payload")}).encode()).hexdigest()


def _queue_event(event):
    delivery_id = "fvg-zone:" + uuid.uuid4().hex
    payload = {**event, "event_delivery_id": delivery_id}
    item = {"delivery_id":delivery_id,"event_type":"fib_fvg_zone_event",
            "rule_version":f"super-agent-{VERSION}","payload":payload}
    item["packet_sha256"] = _packet_hash(item)
    return item


def _validate_event(payload):
    """Validate mirrored events too; MIRROR mode is not an integrity exemption."""
    if not isinstance(payload,dict):raise ValueError("Tracker event must be an object")
    occurred=_timestamp(payload.get("time_utc"),"event occurrence timestamp")
    formed=_timestamp(payload.get("formed_time"),"event formation timestamp")
    if formed>occurred:raise ValueError("Tracker event precedes formation")
    zone={"type":payload.get("direction"),"formed_time":payload.get("formed_time"),"low":payload.get("low"),"high":payload.get("high")}
    if _zone_id(payload.get("timeframe"),zone)!=payload.get("id"):
        raise ValueError("Tracker event identity/geometry mismatch")
    states={"OPEN","PARTIAL","FILLED","INVERTED","EXPIRED"}
    state=payload.get("state");event=payload.get("event")
    if not isinstance(state,str) or state not in states or not isinstance(event,str):
        raise ValueError("Invalid tracker event state/type")
    if event=="NEW_ZONE":
        if state=="EXPIRED":raise ValueError("New tracker zone cannot be expired")
    elif event not in {old+"_TO_"+state for old in states if old!=state}:
        raise ValueError("Tracker transition does not match event state")


def _validate_item(item, *, receipt=False):
    expected = _PACKET_KEYS | ({"event_hash"} if receipt else set())
    if not isinstance(item, dict) or set(item) != expected:
        raise ValueError("Malformed tracker publication packet")
    delivery_id = item["delivery_id"]
    if not isinstance(delivery_id, str) or not delivery_id.startswith("fvg-zone:") or len(delivery_id) != 41:
        raise ValueError("Invalid tracker delivery identity")
    if item["event_type"] != "fib_fvg_zone_event" or not isinstance(item["rule_version"], str) or not item["rule_version"]:
        raise ValueError("Invalid tracker event type/version")
    payload = item["payload"]
    if not isinstance(payload, dict) or payload.get("event_delivery_id") != delivery_id:
        raise ValueError("Tracker payload/delivery identity mismatch")
    _validate_event(payload)
    if item["packet_sha256"] != _packet_hash(item):
        raise ValueError("Tracker publication packet checksum mismatch")
    if receipt and (not isinstance(item["event_hash"], str) or len(item["event_hash"]) != 64 or any(char not in "0123456789abcdef" for char in item["event_hash"])):
        raise ValueError("Invalid tracker audit receipt")


def _check_targets(state_path, events_path, audit_logger):
    if state_path == events_path:
        raise ValueError("Tracker state and event paths must be different")
    if audit_logger is not None:
        if not hasattr(audit_logger, "path") or not callable(getattr(audit_logger, "write_once", None)) or not callable(getattr(audit_logger, "read_verified", None)):
            raise ValueError("Tracker audit sink requires an idempotent AuditLogger")
        if _path(audit_logger.path) in {state_path, events_path}:
            raise ValueError("Tracker/audit paths must not alias")


def _prepare_publication(state, audit_logger):
    if state.get("schema_version", 1) < STATE_SCHEMA:
        return {"mode":"AUDIT" if audit_logger is not None else "MIRROR",
                "audit_path":str(_path(audit_logger.path)) if audit_logger is not None else None,
                "pending":[],"receipts":[],"acknowledged_count":0,"last_batch":{"generated_utc":state.get("generated_utc") or datetime.now(timezone.utc).isoformat(),"event_count":0,"events":[]}}
    publication = copy.deepcopy(state.get("publication"))
    if not isinstance(publication, dict) or set(publication) != {"mode", "audit_path", "pending", "receipts", "acknowledged_count", "last_batch"}:
        raise ValueError("Malformed tracker publication state")
    if publication["mode"] not in {"AUDIT", "MIRROR"} or not isinstance(publication["pending"], list) or not isinstance(publication["receipts"], list):
        raise ValueError("Invalid tracker publication mode/queues")
    if isinstance(publication["acknowledged_count"], bool) or not isinstance(publication["acknowledged_count"], Integral) or publication["acknowledged_count"] != len(publication["receipts"]):
        raise ValueError("Tracker acknowledgment count/receipts mismatch")
    if publication["mode"] == "MIRROR":
        if publication["audit_path"] is not None or publication["receipts"]:
            raise ValueError("Mirror-only tracker cannot have audit receipts")
    else:
        if audit_logger is None or not _audit_target_matches(publication["audit_path"], audit_logger.path):
            raise ValueError("Tracker is bound to a different/missing audit sink; verified relocation required")
    ids = set()
    packets = {}
    for receipt, items in ((False, publication["pending"]), (True, publication["receipts"])):
        for item in items:
            _validate_item(item, receipt=receipt)
            if item["delivery_id"] in ids:
                raise ValueError("Duplicate tracker publication delivery ID")
            ids.add(item["delivery_id"]);packets[item["delivery_id"]] = item["payload"]
    batch = publication["last_batch"]
    if not isinstance(batch, dict) or set(batch) != {"generated_utc", "event_count", "events"} or not isinstance(batch["events"], list) or isinstance(batch["event_count"], bool) or not isinstance(batch["event_count"], Integral) or batch["event_count"] != len(batch["events"]):
        raise ValueError("Malformed tracker event mirror snapshot")
    _timestamp(batch["generated_utc"], "batch generation timestamp")
    batch_ids = set()
    for event in batch["events"]:
        if not isinstance(event, dict) or not isinstance(event.get("event_delivery_id"), str) or event["event_delivery_id"] in batch_ids:
            raise ValueError("Malformed/duplicate mirrored tracker event")
        _validate_event(event)
        batch_ids.add(event["event_delivery_id"])
        if publication["mode"] == "AUDIT" and (event["event_delivery_id"] not in packets or _canonical(event) != _canonical(packets[event["event_delivery_id"]])):
            raise ValueError("Tracker mirror lacks/mismatches publication evidence")
    # Validate the original snapshot before promotion can replace its contents.
    # Already mirrored history was never promised as audited evidence.
    if publication["mode"]=="MIRROR" and audit_logger is not None:
        publication["mode"]="AUDIT"
        publication["audit_path"]=str(_path(audit_logger.path))
        publication["last_batch"]["events"]=[copy.deepcopy(item["payload"]) for item in publication["pending"]]
        publication["last_batch"]["event_count"]=len(publication["pending"])
    return publication


def _verify_receipts(publication, audit_logger):
    if publication["mode"] != "AUDIT":
        return
    records = audit_logger.read_verified(audit_logger.path)
    indexed = {}
    for record in records:
        if "delivery_id" in record:
            indexed.setdefault(record["delivery_id"], []).append(record)
    for receipt in publication["receipts"]:
        matches = indexed.get(receipt["delivery_id"], [])
        if len(matches) != 1:
            raise ValueError("Acknowledged tracker audit event is missing/duplicated")
        record = matches[0]
        body = {key:value for key,value in record.items() if key not in {"event_time_utc", "previous_event_hash", "event_hash"}}
        expected = {"delivery_id":receipt["delivery_id"],"event_type":receipt["event_type"],"rule_version":receipt["rule_version"],**receipt["payload"]}
        if record["event_hash"] != receipt["event_hash"] or _canonical(body) != _canonical(expected):
            raise ValueError("Acknowledged tracker audit event differs from receipt")


def _mark_published(state, state_path, receipts):
    acknowledged = copy.deepcopy(state)
    acknowledged["publication"]["receipts"].extend(receipts)
    acknowledged["publication"]["acknowledged_count"] += len(receipts)
    acknowledged["publication"]["pending"] = []
    _atomic_json(state_path, acknowledged)
    return acknowledged


def _publish_pending(state, state_path, events_path, audit_logger):
    publication = state["publication"]
    _verify_receipts(publication, audit_logger)
    # State is authoritative; the mirror is replaceable, never the recovery journal.
    _atomic_json(events_path, publication["last_batch"])
    receipts = []
    for item in publication["pending"]:
        if publication["mode"] == "AUDIT":
            event_hash = audit_logger.write_once(item["delivery_id"], item["event_type"], item["payload"], rule_version=item["rule_version"])
            receipts.append({**item, "event_hash":event_hash})
    if publication["pending"]:
        if publication["mode"] == "AUDIT":
            verification = copy.deepcopy(publication)
            verification["receipts"].extend(receipts)
            for receipt in receipts:
                _validate_item(receipt, receipt=True)
            _verify_receipts(verification, audit_logger)
        return _mark_published(state, state_path, receipts)
    return state


def update_zone_tracker(packet, state_path="data/fib_fvg_zone_state.json",
                        events_path="data/latest_fib_fvg_events.json",
                        expire_after_cycles=6, now=None, *, audit_logger=None):
    state_path, events_path = _path(state_path), _path(events_path)
    _check_targets(state_path, events_path, audit_logger)
    with _thread_lock(state_path), _cross_process_lock(state_path):
        return _update_locked(packet, state_path, events_path, expire_after_cycles, now, audit_logger=audit_logger)


def recover_zone_tracker(state_path="data/fib_fvg_zone_state.json",
                         events_path="data/latest_fib_fvg_events.json", *, audit_logger=None):
    """Deliver committed research transitions without requiring a new broker tick.

    Schema-1/2 history is not backfilled: migration occurs on a normal valid update.
    Audit binding is explicit and path-pinned. MIRROR mode is not audit evidence.
    """
    state_path, events_path = _path(state_path), _path(events_path)
    _check_targets(state_path, events_path, audit_logger)
    with _thread_lock(state_path), _cross_process_lock(state_path):
        if not state_path.exists():
            return None
        state = _load(state_path, {})
        _validated_zones(state)
        if state.get("schema_version", 1) < STATE_SCHEMA:
            return {"state":state,"latest_events":None,"recovered_event_count":0,"migration_required":True}
        original = copy.deepcopy(state["publication"])
        state["publication"] = _prepare_publication(state, audit_logger)
        recovered = len(state["publication"]["pending"])
        state = _publish_pending(state, state_path, events_path, audit_logger)
        if not recovered and state["publication"] != original:
            _atomic_json(state_path, state)
        return _public_snapshot(state, state["publication"]["last_batch"], recovered)



def _public_snapshot(state, latest, recovered):
    view = copy.deepcopy(state)
    publication = view.pop("publication")
    verified_payloads = {item["delivery_id"]:_canonical(item["payload"]) for item in publication["receipts"]}
    view["publication_health"] = {
        "mode":publication["mode"],"pending_events":len(publication["pending"]),
        "acknowledged_events":publication["acknowledged_count"],
        "audited":publication["mode"] == "AUDIT",
        "unverified_history_rows":sum(verified_payloads.get(row.get("event_delivery_id")) != _canonical(row) for row in view["event_history"]),
    }
    return {"state":view,"latest_events":copy.deepcopy(latest),"recovered_event_count":recovered}


def _audit_target_matches(binding, current):
    return isinstance(binding, str) and Path(binding).is_absolute() and _path(binding) == _path(current)
