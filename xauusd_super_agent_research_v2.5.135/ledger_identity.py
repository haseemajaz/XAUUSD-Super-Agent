"""Semantic UTC identity with legacy-ID preservation; never silently merge rows."""
from datetime import datetime, timezone
import hashlib
import json
import re


def text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{label} must be a non-empty string')
    return value


def utc_stamp(value, label='timestamp'):
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError(f'{label} must be a timezone-aware datetime')
    if getattr(value, 'nanosecond', 0):
        raise ValueError(f'{label} requires microsecond resolution or coarser')
    return value.astimezone(timezone.utc)


def _stored_utc(value, label, *, legacy_naive):
    if not isinstance(value, str):
        qualifier = 'a' if legacy_naive else 'an aware'
        raise ValueError(f'{label} must be {qualifier} timestamp string')
    # Check the original text before fromisoformat can truncate fractions.
    fractions = re.findall(r'[.,](\d+)', value)
    if any(len(part) > 6 for part in fractions):
        raise ValueError(f'{label} has unsupported submicrosecond precision')
    try:
        stamp = datetime.fromisoformat(value)
        if legacy_naive and stamp.utcoffset() is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        return utc_stamp(stamp, label)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError(f'{label} is invalid or timezone-ambiguous') from exc


def stored_stamp(value, label='stored timestamp'):
    """Strict aware identity timestamp; legacy interpretation is never implicit."""
    return _stored_utc(value, label, legacy_naive=False)


def legacy_stored_stamp(value, label='legacy stored timestamp'):
    """Explicit legacy naive-as-UTC policy with the same precision safeguards."""
    return _stored_utc(value, label, legacy_naive=True)


def stamp_text(value):
    return utc_stamp(value).isoformat(timespec='microseconds')


def signal_key(symbol, pattern):
    side = text(pattern.signal, 'signal side')
    if side not in {'BUY', 'SELL'}:
        raise ValueError('signal side must be BUY or SELL')
    return (text(symbol, 'symbol'), text(pattern.timeframe, 'timeframe'),
            stamp_text(pattern.timestamp), text(pattern.name, 'pattern name'), side)


def canonical_signal_id(symbol, pattern):
    # Structured encoding avoids ambiguity from delimiters in string fields.
    body = json.dumps(['signal-identity-v2', *signal_key(symbol, pattern)],
                      ensure_ascii=True, separators=(',', ':'))
    return hashlib.sha256(body.encode()).hexdigest()


def resolve_signal_id(db, symbol, pattern):
    if not db.in_transaction:
        raise RuntimeError('Signal identity resolution requires an owned transaction')
    key = signal_key(symbol, pattern)
    # SQLite may round equivalent offset timestamps into adjacent seconds.
    # Retain the original bucket even if an adjacent window overflows SQLite calendar bounds.
    # This is only a coarse candidate window; exact aware-UTC equality below decides identity.
    rows = db.execute('''SELECT signal_id,data_time FROM signals
        WHERE symbol=? AND timeframe=? AND pattern=? AND side=?
          AND (datetime(data_time)=datetime(?) OR datetime(data_time) BETWEEN datetime(?, '-1 second') AND datetime(?, '+1 second')
               OR datetime(data_time) IS NULL)''',
        (key[0], key[1], key[3], key[4], key[2], key[2], key[2])).fetchall()
    target = utc_stamp(pattern.timestamp)
    matches = [row['signal_id'] for row in rows
               if stored_stamp(row['data_time'], 'stored signal time') == target]
    if len(matches) > 1:
        raise ValueError('Ambiguous legacy signal identities; explicit reconciliation required')
    if matches:
        return matches[0]
    candidate = canonical_signal_id(symbol, pattern)
    if db.execute('SELECT 1 FROM signals WHERE signal_id=?', (candidate,)).fetchone():
        raise ValueError('Canonical signal ID conflicts with stored identity')
    return candidate


def resolve_candle_id(db, symbol, timeframe, opened):
    if not db.in_transaction:
        raise RuntimeError('Candle identity resolution requires an owned transaction')
    # Keep adjacent SQLite second buckets; exact aware-UTC equality remains authoritative.
    rows = db.execute('''SELECT id,open_time FROM candles
        WHERE symbol=? AND timeframe=?
          AND (datetime(open_time)=datetime(?) OR datetime(open_time) BETWEEN datetime(?, '-1 second') AND datetime(?, '+1 second')
               OR datetime(open_time) IS NULL)''',
        (symbol, timeframe, stamp_text(opened), stamp_text(opened), stamp_text(opened))).fetchall()
    target = utc_stamp(opened)
    matches = [row['id'] for row in rows
               if stored_stamp(row['open_time'], 'stored candle open time') == target]
    if len(matches) > 1:
        raise ValueError('Ambiguous legacy candle identities; explicit reconciliation required')
    return matches[0] if matches else None
