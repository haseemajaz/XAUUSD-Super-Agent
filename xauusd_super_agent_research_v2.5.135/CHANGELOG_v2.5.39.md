# v2.5.39 — Fail-closed HTTP origins, write tokens and clear confirmation

Maintenance only; no strategy, application dependency or automatic execution added.

- Origin parsing fails closed on malformed IPv6/authority, empty/present-invalid Origin, control whitespace, userinfo, paths, queries and fragments rather than accepting or raising unhandled exceptions.
- Server-origin checks now compare actual request scheme plus case-normalized hostname and effective port. Default-port spelling is equivalent; cross-scheme writes are refused. Forwarded headers are not automatically trusted.
- Server loopback token bypass now requires both a numeric loopback peer and a loopback Host. Arbitrary Host requests require a valid token even when their peer is loopback; this closes a write-bypass condition relevant to DNS rebinding/proxy exposure. localhost peer names are not treated as verified socket addresses. IPv4-mapped loopback peers are recognized.
- Token comparison uses exact UTF-8 bytes with constant-time compare_digest. Non-ASCII strings no longer raise its ASCII-only string TypeError; invalid input/encoding fails closed. No normalization, token logging or secret redaction is added.
- Clear-data requests require JSON media type and exactly {"confirm":"CLEAR"}. A bounded strict UTF-8 object parser rejects duplicate keys, NaN/Infinity/exponent overflow, malformed/nonobject bodies and unsupported extra fields before mutation. The existing Flask 64 KiB body limit/JSON 413 handling remains.
- Request reservation/draining stays balanced across denied, malformed, oversized, successful and failing mutations.

## Compatibility and limits

Local localhost/127.0.0.1/[::1] dashboard writes and valid explicit-token remote writes remain supported. Custom Host aliases/reverse proxies no longer inherit token-free access from a loopback peer. Configure the existing XAUUSD_API_TOKEN and correct trusted deployment scheme/Host; do not disable validation to bypass a proxy mismatch. Origin must be a serialized origin, not a page URL with a slash/path. Missing Origin retains non-browser compatibility; an explicitly empty/null Origin is denied.

Callers of remote_write_allowed outside HTTP retain the old optional-Host helper contract. Every HTTP caller must supply Host; server.py does so. Clear clients sending additional fields, UTF-16, duplicate keys or ambiguous bodies must use the documented unambiguous UTF-8 confirmation instead. The dashboard already sends the supported shape.

This is write-boundary hardening, not full network authentication. Read endpoints, CORS configuration, TLS, reverse-proxy trust and firewall exposure require deployment review; CORS does not authorize cross-origin writes. Local same-user code with local access remains trusted. Keep the default loopback bind unless a protected deployment is deliberately configured. No actual browser exploit or native Windows/MT5 certification is claimed.

Schemas stay web/paper/tracker 4/3/3 and OHLC manifest 1. Preserve/back up coordinated history/audit/risk/ownership state before upgrade. Broker shadow/soak/forced-kill/WAL validation remains required; live shared-MT5 SDK backtesting stays disabled.
