"""Small rate-limited logging helpers for degraded but recoverable paths."""

from __future__ import annotations

import logging
import threading
import time
from research_statistics import finite_number


_LOGGER = logging.getLogger("xauusd")
_LOCK = threading.Lock()
_LAST_EMITTED: dict[str, float] = {}
# Retain every in-flight attempt: a shorter-interval call may overlap an
# older reservation, and its failure must not erase that older attempt.
_PENDING: dict[str, dict[object, float]] = {}


def _release_pending(key: str, token: object) -> None:
    """Release only this attempt; caller holds _LOCK."""
    pending = _PENDING.get(key)
    if pending is not None:
        pending.pop(token, None)
        if not pending:
            del _PENDING[key]


def warn_rate_limited(
    key: str,
    message: str,
    *,
    interval_seconds: float = 300.0,
) -> bool:
    """Log at most once per key and interval; return whether it was emitted."""
    if not isinstance(key, str) or not key.strip():
        raise ValueError("Warning key must be nonempty text")
    interval = finite_number(interval_seconds, "Warning interval")
    if interval < 0:
        raise ValueError("Warning interval must be nonnegative")
    now = time.monotonic()
    token = object()
    with _LOCK:
        previous = _LAST_EMITTED.get(key)
        pending = _PENDING.get(key)
        if pending:
            latest_pending = max(pending.values())
            previous = max(previous, latest_pending) if previous is not None else latest_pending
        if previous is not None and now - previous < interval:
            return False
        _PENDING.setdefault(key, {})[token] = now
    try:
        # Logging remains outside our lock: handlers may re-enter this helper.
        _LOGGER.warning(message)
    except BaseException:
        with _LOCK:
            _release_pending(key, token)
        raise
    with _LOCK:
        previous = _LAST_EMITTED.get(key)
        _LAST_EMITTED[key] = max(previous, now) if previous is not None else now
        _release_pending(key, token)
    return True
