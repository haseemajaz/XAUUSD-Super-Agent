"""Single-file research snapshots: corruption checks, not signed broker evidence."""
from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from ledger_identity import stored_stamp

FORMAT = 'xauusd-web-research-export'
FORMAT_VERSION = 1
MAX_SNAPSHOT_BYTES = 64 * 1024 * 1024


class ResearchExportError(RuntimeError):
    """Malformed, inconsistent, or no longer applicable export."""


def valid_uuid(value):
    if not isinstance(value, str) or len(value) != 32:
        return False
    try:
        return uuid.UUID(hex=value).hex == value
    except (ValueError, AttributeError):
        return False


def _integer(value, label):
    if type(value) is not int or value < 0:
        raise ResearchExportError(f'{label} must be a nonnegative integer')
    return value


def _encoded(payload):
    try:
        return json.dumps(payload, sort_keys=True, separators=(',', ':'),
                          ensure_ascii=True, allow_nan=False).encode('utf-8')
    except (ValueError, TypeError, OverflowError, RecursionError) as exc:
        raise ResearchExportError('Snapshot contains non-JSON or non-finite values') from exc


def seal_snapshot(payload):
    if not isinstance(payload, dict) or 'checksum_sha256' in payload:
        raise ResearchExportError('Snapshot must be an unsigned mapping')
    # Seal the stored JSON representation, not a shallow alias of caller data.
    # Numeric object keys become text on disk and may have a different sort
    # order. Hash only after that conversion, retaining existing JSON policy.
    try:
        snapshot = json.loads(_encoded(payload), object_pairs_hook=_unique_object,
                              parse_constant=_invalid_constant)
    except (ValueError, RecursionError) as exc:
        raise ResearchExportError('Snapshot cannot be read back as JSON') from exc
    return {**snapshot, 'checksum_sha256': hashlib.sha256(_encoded(snapshot)).hexdigest()}


def validate_snapshot(packet):
    if not isinstance(packet, dict):
        raise ResearchExportError('Snapshot must be a mapping')
    expected = {'format','format_version','export_id','exported_at','build_version',
                'research_profile','history_id','clear_epoch','state_revision',
                'source_counts','signals_truncated','setups','signals','analytics',
                'checksum_sha256'}
    if set(packet) != expected:
        raise ResearchExportError('Snapshot fields do not match the supported format')
    if packet['format'] != FORMAT or type(packet['format_version']) is not int or packet['format_version'] != FORMAT_VERSION:
        raise ResearchExportError('Unsupported research snapshot format')
    digest = packet['checksum_sha256']
    if not isinstance(digest, str) or len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
        raise ResearchExportError('Invalid snapshot checksum')
    body = {k:v for k,v in packet.items() if k != 'checksum_sha256'}
    if not hmac.compare_digest(digest, hashlib.sha256(_encoded(body)).hexdigest()):
        raise ResearchExportError('Snapshot checksum mismatch')
    if not valid_uuid(packet['export_id']) or not valid_uuid(packet['history_id']):
        raise ResearchExportError('Invalid snapshot identity')
    try:
        stamp = stored_stamp(packet['exported_at'], 'snapshot timestamp')
        if (stamp - datetime.now(timezone.utc)).total_seconds() > 1:
            raise ValueError('future snapshot timestamp')
    except (ValueError, TypeError, OverflowError) as exc:
        raise ResearchExportError('Invalid or future snapshot timestamp') from exc
    if not isinstance(packet['build_version'], str) or not packet['build_version'].strip():
        raise ResearchExportError('Snapshot build version is required')
    for field in ('clear_epoch','state_revision'):
        _integer(packet[field], field)
    if not isinstance(packet['research_profile'],dict) or not isinstance(packet['analytics'],dict):
        raise ResearchExportError('Snapshot profile and analytics must be mappings')
    if packet['analytics'].get('research_profile') != packet['research_profile']:
        raise ResearchExportError('Snapshot analytics profile mismatch')
    counts=packet['source_counts']
    if not isinstance(counts,dict) or set(counts) != {'setups','signals','price_ticks'}:
        raise ResearchExportError('Invalid source counts')
    for key,value in counts.items():
        _integer(value, key+' count')
    for field in ('setups','signals'):
        rows = packet[field]
        if not isinstance(rows,list) or any(not isinstance(row,dict) for row in rows):
            raise ResearchExportError(f'{field} must be an array of rows')
        ids=[]
        for row in rows:
            value=_integer(row.get('id'), field+' id')
            if value == 0:
                raise ResearchExportError('Row identifiers must be positive')
            ids.append(value)
        if len(ids) != len(set(ids)):
            raise ResearchExportError(f'Duplicate {field} identifiers')
    if counts['setups'] != len(packet['setups']) or counts['signals'] < len(packet['signals']):
        raise ResearchExportError('Snapshot rows contradict source counts')
    if type(packet['signals_truncated']) is not bool or packet['signals_truncated'] != (counts['signals'] > len(packet['signals'])):
        raise ResearchExportError('Signal truncation flag contradicts source counts')
    return packet


def _unique_object(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ResearchExportError('Duplicate JSON object key')
        result[key]=value
    return result


def _invalid_constant(value):
    raise ResearchExportError('Non-finite JSON constant: '+value)


def read_snapshot_file(path):
    # Bounded read on the opened handle, not a racy stat-size check.
    with Path(path).open('rb') as handle:
        raw=handle.read(MAX_SNAPSHOT_BYTES+1)
    if len(raw) > MAX_SNAPSHOT_BYTES:
        raise ResearchExportError('Snapshot exceeds the 64 MiB reader limit')
    try:
        packet=json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_object,
                          parse_constant=_invalid_constant)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ResearchExportError('Malformed research snapshot JSON') from exc
    return validate_snapshot(packet)
