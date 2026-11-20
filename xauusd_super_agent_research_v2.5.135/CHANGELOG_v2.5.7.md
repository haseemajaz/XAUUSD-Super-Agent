# Changelog — v2.5.7

## Tamper-evident audit trail

- Audit records now contain the preceding record hash.
- Added audit verification for JSON validity, record hashes, chain continuity,
  deletion, reordering, and edited content.
- Existing unchained records are supported as a legacy prefix; all newly
  appended records form a chained suffix.
- Logger instances targeting the same resolved path share an in-process lock.
- The previous hash is refreshed before every append.

## News-source availability

- Missing CSV sources are explicitly marked unavailable.
- News decisions expose `source_available`.
- Callers can choose `fail_closed_if_unavailable=True`.
- Availability-policy flags require booleans.

## Runtime health and checker safety

- Feed-age and cycle thresholds must be finite and positive.
- Scanner cycle duration must be finite and nonnegative.
- Health tick timestamps receive explicit datetime/timezone validation.
- Paper-checker expiry must be finite and positive.
- Stored entry, stop, target, MFE, and MAE are validated before evaluation.
- Invalid stored geometry closes once as `ERROR` instead of propagating NaN.
- Future opened timestamps close as `ERROR` rather than bypassing expiry.

## Ledger compatibility

- Paper ledger now uses SQLite `user_version`.
- A database with a newer unsupported schema is rejected before schema
  creation or migration.
- Migration failures close the connection and propagate visibly.

## Verification

- Added 8 focused regression tests.
- 204/204 tests pass.
- Python compilation passes.
- No automatic execution capability was added.