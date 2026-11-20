# Deep pre-enhancement audit — v2.5.15

## Scope and evidence

Baseline: v2.5.14. This pass traced SQLite state -> audit JSONL -> acknowledgment,
shared daily-risk initialization, late trade transitions, and ambiguous ingestion.
It adds crash fault injection and independent-process tests, not strategy variants.

The initial 22 tests failed on the baseline (15 assertion failures, including
subtests, and 12 errors). Several errors were missing outbox/idempotent-delivery
APIs and are not claimed as independent reproduced bugs. Concrete baseline
failures included stale-anchor replacement, relative read/write disagreement,
undetected external state corruption, decreasing peaks, contradictory close status,
late milestones, and accepted ambiguous CSV/state fields.

## Findings and corrections

### 1. Admission and audit publication had a crash gap — high severity

SQLite could commit a paper trade, then the process could stop before the JSONL
append. Conversely, a complete append followed by a crash before delivery tracking
could lead to duplicate replay. There was no persisted publication intent.

Schema 2 introduces an audit outbox. Successful admission, final portfolio denial,
blocked decisions recorded at persistence, and trade closure enqueue immutable
JSON packets inside their SQLite transaction. The packet includes signal/trade
identity, occurrence time, final decision, and originating rule version. Queue
errors roll back the associated state update. WAL + FULL synchronous is explicit.

Delivery uses a globally unique delivery ID and AuditLogger.write_once. One logical
packet receives one durable append/hash. An ID reused with a different packet or
JSON type is rejected. The append is flushed/fsynced before the outbox receipt is
acknowledged in SQLite. A lost acknowledgment leaves the queue pending; replay
returns the existing receipt without appending a duplicate.

Scanner startup and cycles drain/reconcile the queue; alerts wait for successful
flush. Event occurrence time is preserved separately from delivery time. This is
a transactional-outbox protocol, not a shared atomic filesystem/SQLite commit.

### 2. Acknowledged evidence could disappear unnoticed — high severity

A surviving hash-chain prefix alone does not detect removed tail events. Outbox
acknowledgments now bind delivered IDs to their expected hashes and packets.
Reconciliation blocks if acknowledged evidence is absent or changed, including
when an operator points a ledger at the wrong/empty audit file. It does not silently
invent historical records or rewrite receipts.

This protects managed post-upgrade events against inconsistency between the two
stores. It does not authenticate both stores against a privileged attacker editing
both, certify old untracked events, or replace independently trusted backups/heads.

### 3. Multiple risk-manager instances could reset daily loss — high severity

Two managers loaded before the first anchor write both cached missing state. The
second replaced a 10,000 anchor with 9,700, approving despite the actual 3% loss.
An already-running manager also failed to notice external corruption after load.

Every plan now reloads state and initializes/reads its daily anchor under shared
thread and OS file locks. The plan uses a captured local anchor after releasing
the lock, avoiding later instance mutation of the calculation. Corrupt or duplicate-
key state blocks and is preserved. Verified operator repairs are noticed on reload.

### 4. Risk-state reads and writes used different relative bases — high severity

The reader used the current working directory while the atomic writer used the
project root. Restarting from another folder could report missing state and overwrite
a real anchor with current equity. Both now use one resolved project-based path.
Scanner ledger, audit, risk-state, and calendar paths are resolved explicitly; audit
and risk-state locations can be configured alongside a per-account ledger.

No automatic account/broker identity binding is claimed. Separate account profiles
and consistent guard policies remain operator requirements.

### 5. Validation accepted unusable or ambiguous inputs — medium/high severity

Risk configuration converted numeric strings only for validation, then used their
original strings in arithmetic/comparisons. Values are now normalized after checking;
boolean financial values and malformed grade collections are rejected.

Duplicate daily-anchor JSON keys silently selected the last anchor. Duplicate CSV
impact headers could change HIGH into LOW, and excess row fields were ignored.
Strict duplicate-key/header and row-width validation now rejects these cases;
calendar metadata also rejects duplicate JSON keys.

### 6. Late checks/closes could lower observed MFE/MAE — high integrity severity

An older checker snapshot could overwrite peaks after a newer update. SQL now takes
maxima for both live updates and final closes. Check history stores the resulting
persisted peaks, not the stale proposed lower values. This does not yet impose a
broker-timestamp ordering fence on current_price.

### 7. Close states and late actions could contradict reality — high integrity severity

WIN accepted negative/zero P&L; LOSS accepted positive/zero P&L; ERROR accepted
nonzero P&L. These states disagreed with outcome labels and cooldown semantics.
They are rejected at close, and contradictory raw historical rows block portfolio
approval. No automatic historical relabeling is performed.

Late milestone inserts now require OPEN status. The checker respects failed update/
close returns, so losing a state-transition race does not report another successful
STOP/TARGET/expiry action. This is not a full tick-ordering or long-soak certification.

## Validation

- 337/337 tests passed; 29 new tests.
- Targeted recovery/state suite: 29/29 passed.
- Forced kill after admission/before append: one tracked trade, pending packet
  survives, replay publishes once, integrity_check=ok.
- Forced kill after complete append/before acknowledgment: existing durable record
  reused, no duplicate, queue acknowledged on replay, integrity_check=ok.
- Two concurrent drainers publish one logical event and return counts 1 and 0.
- Two independently preloaded risk-manager processes preserve the 10,000 anchor
  and block the 9,700-equity plan.
- Simulated append/ack/queue failures preserve replay intent or roll back state.
- Schema-1 upgrade creates a readable consistent backup with its row preserved.
- Existing cross-process admission, hash-chain, and WAL recovery tests pass.
- Python compilation/AST parsing: 104 source/test files.
- JavaScript syntax: one bundled file and five inline scripts.
- Package payload checksums verified directly from ZIP; ZIP CRC/SHA-256 verified.
- Static scan found no automatic order-submission calls.

Executed on Linux. MT5 interfaces were mocked. No actual Windows broker terminal,
physical power loss, network-filesystem durability, or long scanner soak was tested.

## Upgrade and operational requirements

- Ledger schema is now 2; v2.5.14 rejects it as newer/unsupported. Retain the
  pre-migration backup; do not point old software at the migrated database.
- Back up ledger, audit, and risk state together. Do not restore only one store
  or rotate/delete the audit file without a reconciliation/retention procedure.
- Old pre-outbox trades/events are preserved, not backfilled or newly certified.
- Standalone API callers must invoke drain_audit_outbox before treating evidence
  as published; the scanner does so automatically.
- Missing/changed acknowledged audit evidence stops scanner reconciliation.
  Preserve originals and investigate; do not clear receipts to bypass the gate.
- Relative scanner data paths now use project root. Use explicit absolute paths
  when preserving a deployment that previously relied on another shell directory.

## Remaining gates before enhancements

1. Test the outbox, file locks, FULL/WAL durability, backups, and migration on the
   intended Windows/MT5 installation. Include disk-full, reconnect, rollover,
   stale broker data, spread spikes, DST, and long concurrent scanner/checker runs.
2. A process killed mid-JSON write can leave an incomplete tail. Verification
   fails closed; automatic forensic tail repair is not implemented. Power loss
   and partially durable writes need separate testing and recovery procedures.
3. Account/broker identity is not bound automatically to the ledger/risk profile.
   Missing initial state cannot distinguish first setup from deleted evidence.
   Define profile ownership, account-switch guards, coordinated backup/restore,
   and operator-approved anchor reconstruction.
4. Audit verification and receipt reconciliation scan growing history, and each
   append still verifies the chain. Benchmark large logs and establish indexed
   checkpoints/rotation without weakening receipt guarantees. No throughput or
   long-soak claim is made by these small tests.
5. News and signal freshness remain scanner preflights rather than all being
   re-evaluated inside admission. Current-price updates lack a broker-time ordering
   fence. Direct APIs are paper tracking, not a live order-authorization boundary.
6. Strict calendar coverage still requires authoritative data and explicit policy;
   hashes bind files together, not the truth/authenticity of their contents.

## Recommendation

Treat v2.5.15 as a tested maintenance candidate. The reproduced publication gap
is now recoverable in the tested crash windows, while partial-write recovery,
Windows/broker validation, account identity, and large-history performance remain
release gates. Keep strategy enhancements paused; no automatic execution exists.
