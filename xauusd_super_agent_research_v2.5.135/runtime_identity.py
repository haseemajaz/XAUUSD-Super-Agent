"""Non-secret runtime scope checks; fingerprints are identifiers, not credentials."""
from __future__ import annotations

import hashlib
import json
from numbers import Integral
from datetime import datetime, timezone
from research_statistics import finite_number


def validate_identity_digest(value):
    if not isinstance(value, str) or len(value) != 64 or any(c not in '0123456789abcdef' for c in value):
        raise ValueError('Account identity must be a SHA-256 hexadecimal identifier')
    return value


def account_fingerprint(account):
    if not isinstance(account, dict):
        raise ValueError('Account identity source must be a mapping')
    login = account.get('login')
    if isinstance(login, bool) or not isinstance(login, Integral) or login <= 0:
        raise ValueError('Account identity requires a positive login identifier')
    identity = {'provider': 'MetaTrader 5', 'login': int(login)}
    for key in ('server', 'company', 'currency'):
        value = account.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f'Account identity requires {key}')
        identity[key] = value.strip().upper() if key == 'currency' else value.strip()
    return hashlib.sha256(json.dumps(identity,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def require_same_account(before, after):
    if not isinstance(before, dict) or not isinstance(after, dict):
        raise ValueError('Fresh account observations are required')
    left = validate_identity_digest(before.get('account_identity_sha256'))
    right = validate_identity_digest(after.get('account_identity_sha256'))
    if left != right:
        raise ValueError('Account identity changed during the operation')
    return right


def require_fresh_tick(tick, *, as_of=None, max_age_seconds=30):
    max_age_seconds = finite_number(max_age_seconds, "Tick freshness threshold")
    if max_age_seconds <= 0:
        raise ValueError("Tick freshness threshold must be finite and positive")
    stamp = tick.get("time") if isinstance(tick, dict) else None
    now = datetime.now(timezone.utc) if as_of is None else as_of
    if (
        not isinstance(stamp, datetime) or stamp.utcoffset() is None
        or not isinstance(now, datetime) or now.utcoffset() is None
    ):
        raise ValueError("Tick and evaluation timestamps must be timezone-aware")
    age = (now.astimezone(timezone.utc)-stamp.astimezone(timezone.utc)).total_seconds()
    if age < -1 or age > max_age_seconds:
        raise ValueError("Tick is stale or in the future")
    return stamp.astimezone(timezone.utc)
