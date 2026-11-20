# Deep tracker-publication audit — v2.5.20

## Scope and baseline

v2.5.19 fault injection proved a concrete gap: tracker state/history committed a
transition, event mirroring failed, and retry emitted zero new events. A separate
paper-scanner audit append could similarly fail after tracker state had advanced.
The paper-ledger outbox did not cover these research transitions.

This pass implements a tracker publication protocol rather than strategy features.
31 new tests bring the suite to 497. Initial focused tests also included missing
recovery APIs, so their failure count is not a count of independent reproduced bugs.
Validation is local Linux/synthetic/mock. No actual Windows/Tk/MT5, broker demo fills,
Windows filesystem contention, sustained soak or physical power-loss certification.

## Protocol and corrected boundaries

### 1. Publication intent now commits with the transition

Tracker JSON schema 3 is authoritative. One atomic JSON replacement contains zone
state, historical display rows, the latest batch snapshot, and a private publication
section. Each pending packet includes namespaced UUID delivery identity, immutable
payload checksum, event type, occurrence time and originating rule version. The
transition and its publication intent are not separated by a second state write.

If that primary replacement fails, no mirror/audit publication has been attempted.
If a later mirror or audit append fails, the queued intent remains on disk. No new
broker data is required to recover it. Original occurrence/version metadata remains
separate from the logger's delivery timestamp/version.

The commit relies on existing atomic_write_json behavior: same-directory closed,
fsynced temporary file, replace, and best-effort POSIX directory fsync. Windows
transient replacement retries remain bounded. This is not a multi-file atomic commit,
and does not certify any filesystem's behavior under physical power loss.

### 2. Idempotent delivery and acknowledgment close the tested crash windows

Publication verifies existing audit receipts, writes a replaceable latest-events
mirror, and calls AuditLogger.write_once for each pending packet. The logger fsyncs
its append and either returns the existing matching delivery record or appends one
new record. A conflicting delivery identity/payload fails, not a duplicate success.

Newly returned receipts are checked against the actual verified hash-chain records
before acknowledgment. A successful-looking return without a corresponding append
cannot clear the queue. Pending packets are cleared and receipts/count persisted in
one further authoritative state replacement only after successful verification.

Tested windows:
- State commit -> mirror failure: queued transition survives and is replayed.
- Mirror -> append failure: queued transition survives.
- Partial multi-event append: earlier records are reused while remaining events append.
- Complete append -> interruption before ack: replay reuses the exact delivery ID/hash.
- Ack state-write refusal: old pending queue survives; retry does not duplicate append.
- Forced process exit before mirror and after append/before ack: recovery delivers
  one logical audit record and acknowledges once, using a new process on Linux.

Recovered events can appear again in a returned presentation batch with the same
stable delivery identity, but history and audit do not acquire duplicate transitions.
This protocol is idempotent logical evidence delivery, not exactly-once desktop,
external notification or browser display delivery.

### 3. Receipt reconciliation detects disappearing acknowledged evidence

Receipts retain delivery identity, full expected packet and hash, plus a count.
Recovery/update checks the writer-locked audit hash chain and requires one matching
record for every receipt. A valid surviving prefix is insufficient if an acknowledged
tail event is missing. Changed/duplicated evidence, queue checksum/geometry mismatch,
receipt-list truncation/count disagreement and duplicate identities block operation.
A downgraded schema header carrying publication metadata is rejected rather than
being treated as legacy history and silently discarding queued intent.

The audit sink is path-pinned when audited tracker state is bound. Resolved path
equality and platform-normalized lock keys respect Windows case aliases, rather
than treating different capitalization as a new sink. A different or
missing sink fails before new state transitions. State/events/audit target aliasing
is rejected to avoid destructive cross-format writes or lock deadlocks. Absolute
paths are private runtime metadata and are not emitted in public snapshots.

This depends on intact trusted primary state and an intact audit chain. It is not
cryptographic authentication against coordinated malicious rewriting/deletion of
both tracker state and audit evidence. External anchors/signatures or independent
backups would be needed for that stronger threat model.

### 4. Locking serializes independent tracker writers

A resolved-path thread lock and OS process lock cover read/validate/recover/update/
commit/ack operations. Audit appends use their existing audit lock. The lock order
is tracker -> audit; standard scanner code no longer separately appends each research
transition after update. Same-packet thread and independent-process tests preserve
one logical NEW_ZONE event and one matching audit record.

The runtime single-live-launcher lease remains in place. Library locking does not
make it advisable to run multiple terminal/account profiles in one data directory.
Broker calls/analytical frames are not part of the state/audit lock transaction.
Windows locking behavior was not exercised on a real Windows machine this pass.

### 5. Retention can no longer delete queued delivery intent

Display history remains capped at 500 rows. Pending packets are not trimmed with it;
acknowledged receipts are retained separately. A small-history test commits three
pending events while retaining only two history rows, then recovers all three.

Receipts currently grow without automatic pruning. This deliberately avoids silently
removing evidence-reconciliation anchors, but creates a performance/disk-retention
gate. Full-state replacement and audit verification scale with accumulated history;
large-volume startup/cycle throughput was not benchmarked. Define a verified archive/
checkpoint protocol before pruning, rotating logs or declaring long-soak readiness.

### 6. Public snapshots are not copies of the internal recovery journal

Returned/public/export state excludes private queue/receipt bodies and the local
audit path. It exposes mode, pending/acknowledged counts and unverified retained-history
rows. The audited flag describes current delivery mode, not certification that all
legacy history was delivered or that source market data was authentic.

The latest-events file is a replaceable presentation mirror, not a journal receipt
or proof that all downstream publication finished. Startup recovery can rebuild it
from authoritative state without a new tick. Queue/receipts on disk remain separate
from public presentation data, avoiding unbounded internal receipt export growth.

## Integration and mode boundaries

Desktop startup invokes recover_zone_tracker with its configured AuditLogger before
scanning; normal update passes that same sink. The former self.audit.write loop for
fib_fvg_zone_event is removed. Web main startup recovers before starting its live
thread, and its update uses an audited sink as well.

Web audit path is XAUUSD_AUDIT_LOG if set, otherwise data/audit_events.jsonl. Relative
values resolve from the project folder. When switching from desktop --audit-log to
web, configure the SAME audit file; a mismatched path is intentionally blocked.

Standalone update_zone_tracker without a logger retains MIRROR mode for compatibility.
It can recover its presentation batch but does not claim durable audit evidence.
Passing an AuditLogger promotes pending intent to audited delivery; already mirrored
historical rows are not silently backfilled. Once audited, omitting/changing the sink
is an error. Historical source attribution cannot be invented by migration.

## Upgrade and recovery procedure

1. Stop all old scanner/checker/research writers. Back up tracker state/event mirror,
   complete audit file, paper ledger/WAL state, daily-risk anchor and configuration
   as a coordinated set. Do not share them across accounts/installations.
2. Paper-ledger schema remains 3. Tracker JSON advances from 2 to 3. A valid old
   snapshot gets a .pre-v2520.bak byte-copy before migration. Schema-1 ID migration
   also retains its earlier backup. An incompatible/conflicting backup blocks.
   v2.5.19 cannot read tracker schema 3: do not downgrade the live state in place.
3. Preserve the intended audit path. During the first schema-3 binding, the selected
   resolved absolute path is stored. AFTER binding, do not casually copy the data
   to another folder/change --audit-log or XAUUSD_AUDIT_LOG. No automatic relocation
   tool is provided: retain/restore the bound path or perform a separately verified
   migration. Removing the binding/receipts is not an acceptable workaround.
4. Start exactly one standard launcher. Startup recovery can finish queued delivery
   without a fresh broker tick. Valid schema-1/2 history migrates during the next
   valid update; startup does not invent unpublished legacy evidence.
5. For explicit offline recovery from the application directory, use the existing
   virtual environment and the same bound audit target, for example:

```bat
.venv\Scripts\python.exe -c "from fib_fvg_tracker import recover_zone_tracker; from audit_log import AuditLogger; r=recover_zone_tracker(audit_logger=AuditLogger('data/audit_events.jsonl')); print('No tracker state' if r is None else {'recovered':r.get('recovered_event_count'), 'migration_required':r.get('migration_required',False)})"
```

Replace that audit path only with the actual bound target. Do not delete/truncate a
bad log, clear receipts, or reset the ledger/risk anchor to make recovery succeed.
Partial/malformed JSONL tails still fail closed and need forensic recovery. If the
primary tracker state itself is lost/corrupted, queued intent cannot automatically
be reconstructed by this protocol: restore/reconcile verified backups.

## Validation

- 497/497 full suite; 31 new recovery regressions.
- Two subprocess forced-exit windows and four independent same-packet writers.
- Eight concurrent threads, partial batches, failed primary/mirror/append/ack writes.
- Original version retained, stable identities, false receipt rejection, deleted
  acknowledged tail, corrupt chain, wrong/missing/aliased sink, truncated/duplicate
  receipts, capped display-history versus untrimmed pending intent.
- Schema-2 backup/migration, no legacy backfill, mirror-only/audited promotion,
  hidden private export state, startup/caller integration checks.
- Existing actual analytical-builder/export and mocked full scanner/web tests remain.
- Source/package test rerun, Python parse/compile, Node syntax, production execution-
  marker scan, ZIP CRC/member set and payload hashes recorded separately.

## Remaining gates before enhancements

The v2.5.19 reproduced publication-loss window is addressed by the tested protocol,
not by claiming an atomic filesystem/JSONL transaction. Remaining prerequisites:

- Actual intended Windows/Tk/MT5 startup, reconnect, stale/partial frames, account
  transitions, file contention and long scanner/checker soak under realistic load.
- Windows forced interruption/WAL recovery and physical/storage failure assessment;
  local process-exit tests are not power-loss certification.
- Benchmark growing receipt/state/audit verification costs and design safe archive/
  retention/relocation procedures before operating indefinitely.
- External evidence anchors and coordinated backups; filesystem corruption or
  malicious coordinated rewrite is not prevented by ordinary checksums alone.
- Persistent account ownership for legacy web research storage and isolation of
  research tracker profiles. Delivery identity does not authenticate broker origin.
- Research packet persistence-health/cache cutoff coherence, theoretical FVG OHLC
  fill limitations, calibration/drift and full bid/ask/demo-fill comparisons.

Recommendation: use v2.5.20 as a maintenance candidate. Keep strategy enhancements
paused until broker-connected and long-duration operational gates pass. Local test
success is not a claim of zero bugs, execution accuracy, profit or production readiness.
