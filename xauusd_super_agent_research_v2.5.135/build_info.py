"""Build identity and strict, detached research reproducibility metadata.

Callers must not pass secrets. These hashes are not signatures or full run IDs.
"""
from __future__ import annotations
import hashlib
import json
import math
import platform
import sys
from datetime import datetime, timezone
from typing import Any

VERSION = "2.5.137"
BUILD_REVISION = "v25137-contracts-coverage-platform-2026-11-v1"
_RESERVED_PROVENANCE = frozenset({
    "build_version", "build_revision", "generated_utc", "configuration", "configuration_sha256", "runtime",
})


def _json_snapshot(value, active=None):
    """Copy native finite JSON trees without lossy default=str/key coercion."""
    if active is None:
        active = set()
    kind = type(value)
    if value is None or kind in (str, bool, int):
        return value
    if kind is float:
        if not math.isfinite(value):
            raise ValueError("Metadata numbers must be finite")
        return value
    if kind not in (dict, list):
        raise ValueError("Metadata requires native JSON values; normalize objects explicitly")
    identity = id(value)
    if identity in active:
        raise ValueError("Metadata must not contain cycles")
    active.add(identity)
    try:
        if kind is dict:
            if any(type(key) is not str for key in value):
                raise ValueError("Metadata object keys must be strings")
            return {key: _json_snapshot(item, active) for key, item in value.items()}
        return [_json_snapshot(item, active) for item in value]
    finally:
        active.remove(identity)


def _encoded_snapshot(value):
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=True, allow_nan=False).encode("utf-8")
    except (ValueError, TypeError, OverflowError, RecursionError) as exc:
        raise ValueError("Metadata cannot be encoded as finite canonical JSON") from exc


def _mapping_snapshot(value):
    if type(value) is not dict:
        raise ValueError("Configuration and context must be native JSON mappings")
    try:
        return _json_snapshot(value)
    except RecursionError as exc:
        raise ValueError("Metadata nesting exceeds supported depth") from exc


def configuration_fingerprint(configuration: dict[str, Any]) -> str:
    """Stable hash of native finite JSON config; historical valid hashes unchanged."""
    snapshot = _mapping_snapshot(configuration)
    return hashlib.sha256(_encoded_snapshot(snapshot)).hexdigest()


def provenance(configuration: dict[str, Any], **context: Any) -> dict[str, Any]:
    """Capture detached caller metadata and prevent core lineage overrides."""
    if _RESERVED_PROVENANCE.intersection(context):
        raise ValueError("Context must not overwrite core provenance fields")
    snapshot = _mapping_snapshot(configuration)
    extras = _mapping_snapshot(context)
    # Validate context encodability too; caller data must not rely on later
    # permissive persistence to stringify objects or emit NaN/Infinity.
    _encoded_snapshot(extras)
    return {
        "build_version": VERSION,
        "build_revision": BUILD_REVISION,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "configuration": snapshot,
        "configuration_sha256": hashlib.sha256(_encoded_snapshot(snapshot)).hexdigest(),
        "runtime": {
            "python": platform.python_version(),
            "implementation": platform.python_implementation(),
            "platform": sys.platform,
        },
        **extras,
    }
