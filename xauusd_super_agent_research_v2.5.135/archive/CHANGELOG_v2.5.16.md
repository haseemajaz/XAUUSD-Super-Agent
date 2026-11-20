# v2.5.16 — Account scope, quote ordering, and expiry integrity

Maintenance only; no new strategies or automatic order-execution capability.

## Corrections

- Preserve MT5 `time_msc`, validate it against seconds, reject boolean prices,
  and require the terminal's connected flag rather than non-null terminal info.
- Persist per-trade UTC observation/price watermarks. Ignore older and identical
  observations; reject conflicting prices at one timestamp and timestamp-free
  overrides. Watermarks and paper updates/close/outbox records commit together.
- Restrict checker quotes to the stated symbol; reject ambiguous symbol-free
  checks spanning multiple open symbols. Reject submicrosecond timestamps rather
  than silently truncate them into duplicate observations.
- Resolve the forward horizon using quote observation time. Post-horizon target
  or stop observations produce EXPIRED marks, not claimed horizon fills. Valid
  pre-horizon target observations can still resolve when processing is delayed.
- Do not let positive EXPIRED marks offset the conservative weekly-loss gate;
  negative expiry marks remain included as a risk estimate.
- Bind paper ledgers to account fingerprint plus exact broker symbol (schema 3).
  Require matching persisted signal context at admission. Bind daily-risk anchors
  to the same account without resetting a verified legacy anchor.
- Require explicit legacy adoption; block changed accounts, missing owned anchors,
  and unknown ownership. Preserve pre-migration ledger backups.
- Recheck account identity around quote/frame collection, export, and admission.
  Clear scanner caches after errors. In the read-only web app, enforce quote
  freshness and clear live readiness/chart packets on invalid observations.
- Export validated account fingerprint provenance without adding raw login to
  the account/export payloads. Fingerprints are scope labels, not authentication.
- Expose coordinated ledger/audit/risk-state paths, legacy adoption, and strict
  calendar options on the paper scanner CLI.

## Validation and compatibility

378 tests pass (41 new), including profile persistence/mismatch, schema-2 migration
backup, reopened watermarks, failed-outbox rollback, account-switch mocks, actual
scanner/web control-flow harnesses, and quote/horizon boundaries. Static and
archive checks are recorded in VALIDATION_REPORT_v2.5.16.txt.

Schema 3 is not backward-readable by schema-2 builds. Stop writers and retain
coordinated state backups before upgrading. Adoption is operator verification,
not proof that old history came from the selected account. Web legacy research
storage still needs separate directories per account across process restarts.
Linux/mock tests do not establish Windows/MT5 broker readiness or actual fills.
