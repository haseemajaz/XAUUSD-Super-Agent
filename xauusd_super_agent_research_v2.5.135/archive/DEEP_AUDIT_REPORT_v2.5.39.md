# Deep audit — v2.5.39

## Scope

Reviewed framework-independent HTTP origin/token predicates, Flask mutation protection, clear-data request parsing, size limits and request-drain hooks. Confirmed defects were reproduced with direct predicates and real Flask requests executing extracted server functions against mocked mutation callbacks; no real database was cleared and no broker was connected.

## Findings and fixes

1. urlsplit could raise on malformed IPv6 origins, and compare_digest on non-ASCII string tokens raised TypeError. Both paths could return server failures instead of controlled refusal. Authority validation now catches malformed inputs; token comparison uses exact UTF-8 bytes and refuses invalid types/encoding.
2. Comparing only raw netloc ignored scheme and accepted non-origin URL components. Actual server request scheme, normalized hostname and effective port now define the comparison. Credentials, paths/queries/fragments, control whitespace and malformed authorities fail closed. Absent Origin retains the CLI/non-browser compatibility contract; present empty/null origins do not.
3. Loopback remote_addr alone bypassed token checks, even with an arbitrary matching Host/Origin. A crafted Flask request with a loopback peer and attacker-named Host reached the mutation callback in the old build. The HTTP bypass now also requires a loopback Host. Otherwise an exact valid token is required. This is a reproduced policy weakness relevant to rebinding/proxy scenarios, not a demonstration of a browser exploit on the user's installation. No forwarding-header trust is introduced.
4. Silent permissive JSON parsing accepted duplicate confirmation keys and extra/nonfinite data. The destructive route now uses bounded strict UTF-8 JSON and exact confirmation shape. Duplicate fields cannot silently override an earlier cancellation. Wrong body type/content type/encoding/fields fails before the mocked database operation; oversize requests retain the existing JSON 413 response.
5. Failure/denial integration tests verify request reservations return to zero, so malformed/auth-failed requests do not prevent later worker draining. Existing profile-scope guards and mutation failure responses remain tested. Isolated request fixtures were updated to bytes/media-type input, without weakening their no-mutation and profile-blocking assertions.

## Validation

24 added methods cover malformed origin types/IPv6/authorities/control whitespace, paths and credential components, scheme/port/case behavior, token types/Unicode, arbitrary Host loopback writes, local IPv6 compatibility, explicit remote/custom-host token access, strict clear bodies, oversize requests and request accounting. Against v2.5.38 this suite produced 22 assertion failures and 25 errors across subcases. These are test outcomes, not independent bug counts; some errors also reflect the newly required scheme-aware helper interface and stricter contracts.

All 1,198 source tests passed. Syntax, clean staging and fresh extracted-package QA are in VALIDATION_REPORT_v2.5.39.txt and the release handoff. Current build assertions advanced to 2.5.39. No strategy, dependency or automatic order execution was added.

## Important boundaries and remaining work

- GET/read endpoints are not made authenticated by this change. A loopback write guard alone is not comprehensive DNS-rebinding/read-confidentiality protection. Maintain the default loopback binding and review Host/read authentication/firewall/proxy controls before LAN or Internet exposure.
- Host and scheme must reflect the actual trusted deployment. X-Forwarded-* headers are not trusted implicitly. Legitimate custom alias/proxy writes require a token; TLS termination needs deliberate trusted host/scheme handling. Do not weaken origin checks as a workaround.
- CORS is not authentication. Existing CORS settings do not authorize cross-origin mutation. Token secrecy, rotation, request/header limits, logging/redaction and transport security remain deployment responsibilities.
- Supported authorities are ASCII DNS/IP forms with valid ports; scoped IPv6 names, malformed ports and non-serialized origins are intentionally refused. Exact UTF-8 token comparison does not normalize visually similar Unicode strings.
- Missing Origin still supports non-browser local clients. Trusted local same-user code is not excluded by this boundary; it is not a defense against arbitrary local code execution.
- The helper's optional Host argument preserves old standalone peer-only callers. HTTP integrations must pass Host; the server does. Strict clear confirmation changes permissive legacy client contracts deliberately.
- Native Windows/Python/Tk/MT5 startup, reconnect, stale feeds, rollover/DST, frozen signal/demo-fill comparisons, sustained concurrent soak and forced-kill/WAL/backup recovery remain enhancement gates. Linux fixtures do not certify those properties.

Schemas stay web/paper/tracker 4/3/3 and OHLC manifest 1. Histories/audit/risk/ownership records remain untouched. Stop launchers and back up/preserve coordinated state before replacing code. Live shared-MT5 SDK backtesting stays disabled. No full security certification, profitability claim or assertion that all possible bugs are removed is made.
