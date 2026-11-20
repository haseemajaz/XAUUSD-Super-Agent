# Deep audit — v2.5.45

## Scope and baseline recovery

Reviewed the persistent paper-ledger transaction boundary, event writes, native connection reuse, risk/drift readers and cleanup behavior after uncertainty. The audit workspace had to be recovered from the delivered v2.5.44 ZIP: its archive SHA-256 and every manifest payload checksum were verified before extraction. The existing Flask test dependencies were installed in the isolated QA environment; shipped dependency requirements were not changed. All fixtures use synthetic temporary SQLite data, not broker orders or production account history.

## Confirmed defects

The prior _admission_transaction handled BEGIN outside its try boundary and allowed a rollback error to replace the original body/commit error. A failed rollback could leave pending rows and a writer transaction alive on the shared persistent connection. Most writes refused an already-active transaction, but add_event_once used SQLite's ordinary connection context manager: its exit could commit that pending work.

A standalone baseline reproduction inserted a synthetic pending signal, raised a body error and injected rollback failure. An independent reader saw zero persisted rows while in_transaction was True. Calling add_event_once for an absent trade returned False, yet the independent reader then saw one persisted signal. This is unrelated-call transaction contamination, not merely misleading logging.

A late BEGIN failure could leave a reservation active without recovery. A commit exception could be after durable persistence; the old instance nevertheless remained usable after successful rollback. Public read/risk/drift consumers had no explicit quarantine when native rollback/close failed or commit outcome was uncertain.

## Fix

The ledger tracks unusable state and checks it under its reentrant lock in managed data scopes. Uncertainty is marked before attempting native close, so failed disposal cannot restore permission. Public managed data consumers, portfolio evaluate and drift evaluate use this scope. Explicit close bypasses the use gate for cleanup retry but never unquarantines the old instance; successful normal close likewise disallows reuse.

The owned transaction requires no preexisting native transaction, acquires BEGIN inside its try boundary, executes the body and commits explicitly. After a failure, rollback is attempted once while preserving the original exception; secondary failures are diagnostic notes. An active transaction remaining after rollback, inability to inspect its state, rollback failure/interrupt or any commit-phase error triggers quarantine and best-effort close. A commit call returning with an active transaction is refused. Initial transaction-state inspection failure also quarantines. An ordinary body/BEGIN error with a successful, verified rollback leaves the instance usable.

Event writes now use the same owned transaction boundary. They cannot commit a caller's preexisting privileged/native transaction and do not silently roll it back on ownership refusal. Normal event no-op/idempotency behavior remains tested. Existing constructor migration and web binding policies remain unchanged.

## Regression evidence

24 added methods cover failed/interrupted/no-op rollback, close before/after native disposal, cleanup retry, healthy rollback, primary interrupts, commit failure before/after persistence, simultaneous commit/rollback/close failure, no-op commit, BEGIN before/after reservation, failed BEGIN recovery, 13 public-consumer refusal subcases, explicit reopen, caller-owned transaction refusal, event failure and transaction-state inspection failure.

Against recovered v2.5.44: 32 assertion-failure outcomes and 2 errors across 24 methods, including subcases; no skips. These are regression outcomes, not 34 independent bugs. The independent contamination reproduction demonstrates the persisted-row transition directly. All 1,341 current source tests passed. Existing behavior regressions were not relaxed; build-version assertions were advanced to 2.5.45. Syntax, clean staging and extracted archive checks are recorded separately.

## Compatibility and remaining risks

- Quarantine is per in-memory ledger instance, not a durable/global incident lock. Other processes, privileged direct ledger.db access and private helpers are not a security sandbox. Trusted runtime leases/paths and SQLite locking remain necessary.
- Best-effort close is not guaranteed successful disposal. A failed native close can retain locks; reopening may remain blocked until cleanup/process shutdown. Close retry remains available, but does not rehabilitate the instance.
- A commit error can occur after persistence. Quarantine is not proof that trades/signals/outbox were rolled back. Inspect coordinated persisted evidence before any deliberate retry; no automatic repair, rollback of committed work or universal commit-outcome API is added.
- Broker reconnect does not replace the quarantined ledger. Existing scanner error loops may continue reporting a degraded instance; operational restart/reopen is explicit, never automatic permission recovery.
- Pure validation/static helpers do not represent database access. Blocked-plan no-op responses need not touch SQLite. Managed data access and admission remain fail closed; raw native connection operations are privileged and outside this gate.
- The guarded risk/drift consumers now require the managed ledger scope; custom duck-typed ledger integrations must provide equivalent semantics rather than just a raw _lock/db pair.
- Atomic backups still require trusted local/same-filesystem hard-link support. Hidden interrupted-copy stages are not valid recovery inputs or automatic restore files. Structural quick_check is not lineage or cross-file audit/outbox/risk authentication.
- No certification of hardware power loss, every crash boundary, disk exhaustion, network filesystem behavior, native Windows/Python 3.12/Tk/MT5, sustained concurrent scanner/checker/server operation or coordinated forced-kill/WAL restore. Intended broker demo/shadow fill validation remains a pre-enhancement gate.

Schemas remain web/paper/tracker 4/3/3 and OHLC manifest 1. No dependency, strategy expansion or order execution added. This is not production certification or a claim that every possible bug is removed. Stop all launchers and preserve complete coordinated runtime state before upgrade. Shared live-MT5 SDK backtesting remains disabled.
