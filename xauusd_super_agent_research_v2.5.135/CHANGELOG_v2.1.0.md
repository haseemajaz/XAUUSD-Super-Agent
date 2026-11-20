# Changelog — XAUUSD Super Agent v2.1.0

## Operational reliability

- Added `app_paths.py` so web pages, research packets, context files, and AI
  exports resolve from the installed project rather than the caller's current
  working directory.
- Routed scanner packet writes to explicit project-local data paths.
- Added a reusable atomic JSON writer with temporary-file cleanup.
- Preserved localhost as the default bind address.

## Local API hardening

- Removed wildcard CORS. Cross-origin access is disabled by default and can be
  enabled only with the `XAUUSD_CORS_ORIGINS` allow-list.
- Added exact browser origin checks to all mutating HTTP methods.
- Added token-protected remote writes with `XAUUSD_API_TOKEN` and the
  `X-XAUUSD-Token` request header; loopback use remains frictionless.
- Added `Cache-Control: no-store`, `X-Content-Type-Options`, `X-Frame-Options`,
  `Referrer-Policy`, and restrictive `Permissions-Policy` headers.
- Added explicit `{"confirm":"CLEAR"}` confirmation for database clearing.
- Bounded signal-history responses to 1–1,000 rows and rejected unsupported
  timeframe filters.
- Exposed the current HTTP-safety posture in `/api/system/status`.

## Frontend safety

- Updated database-clear requests to send the required confirmation payload
  and show server errors.
- Replaced alert-toast HTML interpolation with text-node rendering so browser
  notes cannot be interpreted as markup.

## Documentation and validation

- Added a deep analysis report and a redesigned v2.1.0 technical handbook.
- Expanded the automated suite from 96 to 101 tests.
- Full Python compilation and all 101 tests pass.
- Automatic order execution remains disabled.