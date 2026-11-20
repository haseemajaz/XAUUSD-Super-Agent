# Changelog — v2.5.15

## Crash-recoverable decision evidence

- Paper-ledger schema 2 adds an audit_outbox with immutable event packets,
  globally unique delivery IDs, origin rule version, and delivery receipts.
- Admission, final portfolio denial, blocked persisted decisions, and trade closes
  enqueue evidence inside the same SQLite state transaction.
- Queue failure rolls back its state change. SQLite explicitly uses WAL + FULL synchronous.
- AuditLogger.write_once serializes append/deduplication under existing writer locks.
  Same ID/packet returns its receipt; conflicting typed packets fail closed.
- Draining/replaying uses durable log append before SQLite acknowledgment.
- Reconciliation validates acknowledged IDs, hashes, and packets; missing/changed
  evidence is an error, not a silently accepted new log.
- Scanner flushes at startup, before scanning, after checks, and after admission;
  alerts occur only after flush success. Old direct signal-audit calls were removed.
- Queued packets preserve their originating build version across later delivery.

## Related correctness fixes

- Daily-risk state is reloaded under shared thread/OS process locks for every plan.
- Stale manager instances cannot replace an already-established daily anchor.
- External corruption and duplicate JSON anchor keys block approval without overwrite.
- Relative risk-state read/write paths match the project's atomic writer.
- Risk configuration numbers are normalized; boolean numbers and malformed grade lists rejected.
- Scanner ledger/audit/risk/calendar paths resolve relative to the project root.
  Explicit audit_path and risk_state_path configuration allow per-account separation.
- MFE/MAE update/close SQL preserves maxima, including persisted check history.
- Closed trades cannot acquire late milestones; rejected checker transitions do not
  emit duplicate success actions.
- WIN requires positive P&L, LOSS negative P&L, ERROR zero P&L. Contradictory legacy
  rows block portfolio approval rather than resetting cooldown/statistical meaning.
- Duplicate CSV headers, excess row fields, and duplicate calendar metadata keys rejected.

## Validation and upgrade boundaries

- 337 passing tests; 29 new tests.
- Forced process kills on both sides of append/ack tested, plus concurrent draining,
  cross-process stale-anchor protection, replay collision, and schema-1 backup/migration.
- Existing paper trades are preserved; pre-outbox evidence is not retroactively certified.
- Schema-2 databases cannot be opened by v2.5.14; retain verified pre-migration backups.
- Incomplete/malformed JSONL tails still fail closed; no automatic evidence truncation.
- No strategy expansion or automatic order execution added.
