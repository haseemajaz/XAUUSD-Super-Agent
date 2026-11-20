# Deep audit — v2.5.44

## Scope and evidence

Followed v2.5.43 cleanup semantics into process-local web ownership verification, persisted binding transactions, database compatibility and guarded access. Fixtures use synthetic identities and temporary SQLite files. No broker, production account or live history was modified. No automatic restore implementation exists to certify; coordinated restore remains an operational gate.

## Confirmed findings

1. Verification was placed in _verified_profiles before the owned binding connection's close. A late close failure made bind_research_profile report failure while subsequent database calls could still report VERIFIED_CURRENT_PROCESS and proceed. Existing-owner rebinding had the same inconsistency. The owner row can already be durable: revoking process verification must not assume it was rolled back or create/reassign a new generation.
2. Binding read ownership/history but did not require the supported schema version or valid research_export_state before mutation/cache publication. Zero, older or future user_version values could receive an owner row; an already-bound future database could be reverified. Malformed export identity/counters and missing core metadata were likewise not validated at this boundary. Later guarded reads might reject the state, but the earlier claim/mutation had already occurred.
3. Known web/paper hybrid table layouts could be bound, and guarded access only checked version/export/profile metadata. An initialized-looking hybrid with cached ownership could still admit web reads/writes. A missing export table escaped as sqlite3.OperationalError rather than a controlled ResearchProfileError.

These are boundary/state consistency defects. They do not establish that an unsupported file could successfully pass every later scanner gate or execute orders.

## Fix and transaction ordering

Binding first latches live access closed. Inside the Python lock it opens an owned connection, validates exact supported version, required core table presence, absence of known paper-table signatures, and the existing export history/counters. It then acquires BEGIN IMMEDIATE and repeats compatibility validation before ownership/history decisions and any mutation. The second check catches metadata changes across preflight/reservation; no privileged external filesystem race certification is implied.

Commit stays explicit. Only after the owned scope exits successfully, including connection close, is detached owner metadata published to process-local verification and returned. The outer failure boundary revokes verification for allocation/preflight/transaction/commit/cleanup errors. A late commit or close error may leave a persisted owner row: a fresh explicit bind validates and reuses the existing generation instead of assigning a replacement or silently authorizing access.

Guarded reads/writes now share the compatibility check. Missing/incompatible known structure and malformed export state are controlled scope refusals. No unbound fallback, auto schema upgrade, metadata repair, history rewrite or automatic retry was introduced. Known-schema/table-presence checks do not authenticate arbitrary schemas or full row provenance.

## Regression evidence

25 new methods use real temporary SQLite connections, late-close/commit subclasses and independently changed metadata. Coverage includes new/existing close failures, explicit rebind retaining generation, commit errors before/after persistence, simultaneous cleanup failure, allocation/BEGIN errors, zero/old/future versions, malformed/missing export state, invalid counters, missing core tables, known paper hybrids, guarded-access rejection, version/export-state changes before reservation, refusal before unsupported-file writer reservation, blocked legacy adoption, failed legacy-copy reader close and detached valid repeated binding.

Against v2.5.43: 17 assertion failures, 1 error and 7 passes. These are regression outcomes, not 18 independent bug counts. All 1,317 current source tests passed. One inherited cleanup fixture now stubs the new compatibility preflight to retain its intended stored-profile error injection; its primary identity and rollback/close assertions remain intact. Build-version expectations were advanced to 2.5.44. Syntax/staging/package verification are recorded separately.

## Limits and next gates

- Failed commit/close does not prove the owner insert was rolled back. Process access is now revoked, but durable state must be inspected before explicit retry. No universal commit-outcome API or transaction repair is introduced.
- Cleanup attempts remain best effort; a native failed close/rollback can leave locks or uncertain outcomes. No forced resource disposal or unsafe automatic retry is added.
- Version/table/export metadata checks are known-compatibility guards, not full column/trigger/catalog validation, source authentication, broker lineage or protection against privileged file replacement. Trusted directories/runtime leases remain necessary.
- Known paper-table names intentionally cause refusal even in a custom hybrid SQLite file. Arbitrary hand-edited/custom databases are not silently grandfathered. Supported older databases require deliberate init/migration, not binding as a substitute.
- The schema validation adds metadata queries to guarded access. The regression suite is not a large-database contention/latency benchmark; sustained scanner/checker/server load remains a gate.
- Atomic backups still require trusted local/same-filesystem hard-link support and fail closed otherwise. Hidden crash stages are not recovery files or automatic restore inputs. quick_check is not coordinated audit/outbox/risk consistency certification.
- Native Windows/Python 3.12/Tk/MT5 startup/reconnect/stale quote/rollover/DST, hardware power loss, forced-kill/WAL/coordinated restore and intended broker demo-shadow fill comparison remain required before enhancements.

Schemas remain web/paper/tracker 4/3/3 and OHLC manifest 1. No dependency, strategy expansion or order execution added. This is not production certification or a claim that every bug is removed. Stop all launchers and preserve coordinated state before replacement. Shared live-MT5 SDK backtesting remains disabled.
