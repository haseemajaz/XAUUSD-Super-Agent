# Deep pre-enhancement audit — v2.5.14

## Scope and reproduction evidence

Baseline: v2.5.13. This audit followed its remaining gates: portfolio admission,
plan binding, UTC portfolio accounting, calendar coverage, and audit readers.
It also traced final decisions into alerts and forward-demo evidence.

The initial 23 tests produced 12 assertion failures, 10 errors for unavailable
or broken APIs, and one pass on the baseline. The unavailable coverage/snapshot
APIs represent missing safeguards, not ten additional independently demonstrated
bugs. Three later evidence tests reproduced false approval through string
truthiness, ignored portfolio blocks, and ignored final admission denials.

## Confirmed defects and safeguards

### 1. Portfolio approval/open race — high severity

Two independent processes persisted individually eligible 0.6%-risk plans and
both opened under a 1.0% portfolio cap, producing 1.2% total risk. Preliminary
approval was not a reservation.

All standard paper open calls now re-evaluate the guard and INSERT while holding
SQLite `BEGIN IMMEDIATE`, serializing independent connections/processes on that
ledger. The scanner supplies its configured guard; compatibility callers get a
default guard. Guards on another connection are rejected. Errors roll back, and
an existing caller-owned transaction is not silently committed.

The two-process regression now admits one plan and denies the other. An exception
inside evaluation leaves no open trade and the connection remains usable. A
forced-kill test inside admission rolls back an uncommitted context change,
releases the database lock, passes integrity_check, and permits subsequent open.
These results do not certify network-share locking or Windows behavior.

### 2. Approval did not bind sizing and levels — high severity

Matching signal identity still allowed a caller to change lots or target after
approval. A reserved plan snapshot now binds symbol, side, entry, stop, target,
lots, risk amount, and risk percent at persistence/open. Snapshot comparisons use
validated numeric values. Zero/boolean financial inputs are rejected.

Old pending signals without a snapshot block until explicitly re-decided. Existing
trade records are preserved. Snapshots are not authenticated against an administrator
editing the database, and a new legitimate record_signal decision can update a
signal; this is not a claim of immutable all-history signal storage.

### 3. Portfolio accounting trusted local timestamp text — high severity

Offset-local dates distorted weekly boundaries and session counts. A Monday-local
loss that was Sunday UTC entered the new week, while a next-day-local opening
belonging to today's UTC session escaped the session quota.

Window comparisons, ordering, and date/hour session counts now normalize timestamps
to UTC. Per-row validation blocks invalid/future/unknown-state records and zero or
missing risk, rather than trusting SUM alone. Closed rows missing P&L fail closed.
Numeric floating configuration fields are normalized; positive-integer settings
require genuine integers, avoiding accepted-but-unusable configurations.

### 4. Final admission was absent from alerts and evidence — high severity

Alerts were sent before INSERT. Evidence approval checked truthiness of the
individual plan, so `"False"` was accepted and a portfolio block could be ignored.

The scanner now captures the transaction's final context, audits it, and alerts
only after successful admission. Forward-demo reports require boolean True and
honor any recorded portfolio/news/final-admission gates for both outcome acceptance
and the approval/completion denominator. Old events lacking those newer fields
retain compatibility as individual-plan evidence; they do not prove final admission.

### 5. Audit verification/read was not one snapshot — high severity

Readers could encounter an in-flight append. A report verified the path, reread it
without the writer lock, and even returned parsed rows after failed verification.
Duplicate JSON keys were also silently collapsed by the decoder.

Writer-locked verification/reads now share canonical-path thread and OS sidecar
locks. Reports receive the exact verified rows in one operation and no rows on
failure. Duplicate keys are rejected. A deliberately paused partial-writer test
shows the reader waits and then returns the complete valid two-record chain.

`read_verified(expected_head=...)` optionally checks an externally trusted head.
No trusted checkpoint is automatically provisioned; an unpinned valid prefix still
cannot prove its tail was not removed or a whole log was not recomputed.

### 6. Calendar availability did not establish coverage — safety gap

A present, header-valid empty/old CSV could release signals, and startup-loaded
content was never refreshed. This release supplies an explicit opt-in policy,
not fabricated coverage inferred from the final scheduled event.

The sidecar defines generated time, coverage start/end, and SHA-256 of the exact
CSV bytes. Required coverage must span [now - minutes_after, now + minutes_before].
Stale/future metadata, absent coverage, or inadequate limits are unavailable and
block when coverage is required. Mismatched hashes/malformed metadata raise and
stop the cycle. The scanner reloads each scan, so changed sources are not ignored.

Defaults remain compatible (`news_require_coverage=False`,
`news_fail_closed_if_unavailable=False`). Operators must deliberately enable strict
policy and provide authoritative metadata. A matching hash detects inconsistent
publication, not false event data or forged source claims.

## Validation

- 308/308 unit and regression tests passed; 33 new tests.
- Targeted admission/evidence/coverage suite: 33/33 passed.
- Python compilation and AST parsing passed for 103 source/test files.
- One bundled JS file and five inline JS scripts passed syntax checks.
- Existing cross-process audit-chain and committed/uncommitted WAL recovery tests passed.
- New simultaneous-process admission, exception rollback, final-snapshot, paused
  audit-reader, trusted-head truncation, and forced-kill admission tests passed.
- Package manifest verified against ZIP bytes; ZIP CRC and archive SHA-256 verified.
- Static source inspection found no automatic order-submission calls.

Execution environment: Linux. MT5 tests are mocks; no intended broker terminal,
Windows filesystem, long scanner soak, or trading edge was validated.

## Remaining gates before enhancements

1. Run the new process-lock/admission/recovery tests on the actual Windows/MT5
   deployment, local filesystem, and broker process model. Avoid network shares
   until locking/durability semantics are established.
2. All writers for one account must share one ledger and consistent portfolio
   policy. Direct SQL/imports can bypass application admission. Account identity,
   broker switching, and daily-risk anchor ownership still need deployment hardening.
3. SQLite and the audit JSONL file do not share an atomic commit. A crash after
   paper admission but before audit append can leave a tracked trade without its
   audit event. Add an outbox/reconciliation protocol before treating lineage as
   complete; admission safety alone does not solve evidence completeness.
4. Supply authoritative calendar coverage and choose fail-closed production policy.
   Publish CSV plus matching metadata consistently. A temporary mismatch stops
   the scan; there is no external calendar fetcher or authenticity verifier.
5. External trusted audit heads are optional, not automatically durable/remote.
   Full-chain verification per append still grows with log size. Define checkpoint,
   rotation, retention, and read-only archive verification policies.
6. Complete frozen-signal/demo shadow validation for rollover, DST, stale ticks
   and bars, reconnects, quote precision, and spread spikes. Strict validation is
   not evidence that a strategy is profitable or free of all bugs.

7. Atomic admission re-evaluates portfolio limits, not every scanner preflight.
   News and signal freshness are scanner checks; long delays or standalone API
   callers still need time-of-admission preflight validation. The API is paper
   tracking only and must not be repurposed as a live order authorization gate.

## Recommendation

Use v2.5.14 as the next tested maintenance candidate, not production certification.
Keep strategy enhancements paused. Atomic paper admission closes the reproduced
portfolio race; the next priorities are crash-consistent audit lineage, account-
scoped state, authoritative calendar coverage, and broker-specific shadow testing.
