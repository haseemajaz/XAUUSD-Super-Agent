# v2.5.20 — Tracker event recovery and evidence reconciliation

Baseline v2.5.19. Maintenance only; no strategy or order-execution enhancement.

- Commit zone transitions and publication intent in one authoritative tracker JSON
  replacement. Pending packets retain occurrence time, originating version, payload
  checksum and globally unique namespaced delivery ID.
- Publish replaceable latest-events mirror and idempotent hash-chained audit records;
  acknowledge only after verifying the returned audit receipts against actual records.
- Replay a failure before mirror/append or after append/before acknowledgment without
  losing the committed transition or duplicating its logical audit record.
- Persist receipts and reconcile missing/changed/duplicate acknowledged evidence.
  Wrong/missing audit targets, path aliasing, corrupt queues and false success receipts
  fail closed. Tracker updates/recovery share thread and OS process locks.
- Add recovery independent of a new quote. Desktop startup and web main startup
  recover pending events; both standard live update paths pass AuditLogger sinks.
- Remove the desktop scanner's separate non-idempotent research-event append.
- Preserve pending events/receipts independently of capped display history.
- Upgrade tracker JSON to schema 3 with pre-migration byte backup. Older history is
  retained but not silently declared delivered/backfilled. Mirror-only library mode
  is distinct from audited mode; promotion audits pending events, not old history.
- Hide private queue/receipt bodies and local audit binding from public/export snapshots;
  expose publication-health counts and unverified retained-history rows instead.
- Compare audit bindings as resolved paths and normalize shared lock keys for
  platform case semantics, avoiding false mismatches for Windows case aliases.
- Pin audited tracker state to its resolved audit-file path. Web supports
  XAUUSD_AUDIT_LOG, resolving relative paths from the installation like desktop config.

Validation: 497/497 tests, 31 new. Includes partial-batch failures, failed ack writes,
false receipts, retention boundaries, schema migration, thread/process contention,
and two forced process-exit commit/append/ack boundaries on Linux.

Paper ledger schema stays 3; tracker moves 2 -> 3. Stop writers/back up coordinated
state first. No automatic audit relocation, receipt pruning, partial-tail truncation,
or loss reconstruction when the authoritative state itself is destroyed. Read the
upgrade and remaining performance/Windows validation gates in the detailed report.
