"""Framework-independent, fail-closed HTTP safety predicates and JSON parsing."""
from __future__ import annotations
import ipaddress
import json
import re
import secrets
from urllib.parse import urlsplit

MAX_JSON_BYTES = 64 * 1024


def _authority(host):
    if not isinstance(host, str) or not host or not host.isascii():
        return None
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in host):
        return None
    try:
        parsed = urlsplit('//' + host)
        if (parsed.netloc != host or parsed.path or parsed.query or parsed.fragment
                or parsed.username is not None or parsed.password is not None):
            return None
        name, port = parsed.hostname, parsed.port
        if not name or port is not None and not 0 < port <= 65535:
            return None
        if ':' in name:
            if not re.fullmatch(r'\[[0-9A-Fa-f:.]+\](?::[0-9]+)?', host):
                return None
            ipaddress.IPv6Address(name)  # No scope/zone identifiers below.
            if '%' in name:
                return None
        else:
            if not re.fullmatch(r'[A-Za-z0-9.-]+(?::[0-9]+)?', host):
                return None
            bare = name[:-1] if name.endswith('.') else name
            if (len(bare) > 253 or not re.fullmatch(r'[A-Za-z0-9.-]+', bare)
                    or any(not label or len(label) > 63 or label.startswith('-')
                           or label.endswith('-') for label in bare.split('.'))):
                return None
        # A bare trailing colon is not a serialized port.
        if host.endswith(':'):
            return None
        return name.lower(), port
    except (ValueError, TypeError, UnicodeError):
        return None


def same_origin(host: str, origin: str | None, *, scheme: str | None = None) -> bool:
    """Compare valid origin scheme/hostname/effective port; no URL paths allowed.

    Absent Origin retains non-browser compatibility. The server supplies its
    actual request scheme; callers without scheme retain host-only comparison.
    Forwarded headers are not trusted here.
    """
    destination = _authority(host)
    if destination is None or scheme is not None and scheme not in {'http','https'}:
        return False
    if origin is None:
        return True
    if not isinstance(origin, str) or not origin or not origin.isascii():
        return False
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in origin):
        return False
    try:
        parsed = urlsplit(origin)
        if (parsed.scheme not in {'http','https'}
                or origin != parsed.scheme + '://' + parsed.netloc):
            return False
        source = _authority(parsed.netloc)
        if source is None or scheme is not None and parsed.scheme != scheme:
            return False
        effective_scheme = parsed.scheme if scheme is None else scheme
        default = 80 if effective_scheme == 'http' else 443
        return (destination[0], destination[1] or default) == (source[0], source[1] or default)
    except (ValueError, TypeError, UnicodeError):
        return False


def _loopback_address(value):
    if not isinstance(value, str) or not value or '%' in value:
        return False
    try:
        address = ipaddress.ip_address(value)
        mapped = getattr(address, 'ipv4_mapped', None)
        return (mapped or address).is_loopback
    except ValueError:
        return False


def loopback_host(host):
    parsed = _authority(host)
    return parsed is not None and (parsed[0] in {'localhost','localhost.'} or _loopback_address(parsed[0]))


def allowed_request_host(host, configured_hosts=""):
    """Allow loopback authorities or explicitly listed exact authorities.

    Entries include ports when the browser's Host header includes one. No DNS
    lookup, wildcard, forwarded header or request-provided host is trusted.
    An allow-list entry does not authenticate a reader or grant write access.
    """
    parsed = _authority(host)
    if parsed is None:
        return False
    if loopback_host(host):
        return True
    if not isinstance(configured_hosts, str):
        return False
    for item in configured_hosts.split(','):
        candidate = _authority(item.strip())
        if candidate is not None and candidate == parsed:
            return True
    return False


def remote_write_allowed(remote_addr, configured_token, supplied_token, *, host=None):
    """Loopback-peer AND loopback-Host bypass, otherwise exact token match.

    The optional Host preserves the old standalone helper contract; HTTP callers
    must always provide their Host. DNS/forwarded peer names are never trusted.
    """
    if host is not None and _authority(host) is None:
        return False
    if _loopback_address(remote_addr) and (host is None or loopback_host(host)):
        return True
    if (not isinstance(configured_token,str) or not configured_token
            or not isinstance(supplied_token,str)):
        return False
    try:
        return secrets.compare_digest(configured_token.encode('utf-8'), supplied_token.encode('utf-8'))
    except (ValueError, TypeError, UnicodeError):
        return False


def strict_json_object(raw):
    """Read one bounded UTF-8 JSON object; reject duplicate/nonfinite evidence."""
    if not isinstance(raw, bytes) or len(raw) > MAX_JSON_BYTES:
        raise ValueError('JSON body must be UTF-8 bytes within the 64 KiB limit')
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate JSON object key')
            result[key] = value
        return result
    def invalid(value):
        raise ValueError('Non-finite JSON constant')
    try:
        packet = json.loads(raw.decode('utf-8'), object_pairs_hook=unique, parse_constant=invalid)
        # JSON numeric exponents can overflow without parse_constant being called.
        json.dumps(packet, allow_nan=False)
    except (ValueError, TypeError, UnicodeError, RecursionError, OverflowError) as exc:
        raise ValueError('Invalid strict JSON request body') from exc
    if not isinstance(packet, dict):
        raise ValueError('JSON request body must be an object')
    return packet
