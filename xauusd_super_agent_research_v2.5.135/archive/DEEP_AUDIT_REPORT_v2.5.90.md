# Deep stabilization audit — v2.5.90

## Outcome
Continued from the exact delivered v2.5.89 archive. Reproduced and corrected runtime lease ownership loss, related cleanup-error masking, and MT5 initialization error masking. No enhancements, trading-strategy changes, risk-rule changes, dependency changes, schema migrations or runtime-data resets were added. This remains research/paper software; enhancements stay paused.

## 1. Failed lease cleanup can be falsely reported as released
The prior RuntimeLease clears its handle and owner before native unlock/close. If both operations fail while the descriptor stays open, it forgets a still-locked descriptor. RuntimeWorkers correctly refuses the first failed shutdown, but its next call sees a lease with no handle and can report released=True despite continued lock contention. This is reproduced with a real Linux flock: the forced unlock and wrapper-close failures leave a competing acquisition blocked. The old shutdown retry nevertheless reports success.

The correction retains the handle until its closed state is confirmed. An uncertain/open handle is quarantined: acquire refuses reuse without opening another descriptor. Explicit close/shutdown retries attempt the remaining cleanup. A successful unlock is remembered, avoiding an unnecessary second unlock after close alone fails. RuntimeWorkers itself is unchanged; its existing released flag now receives the correct close outcome. Native cleanup is not guaranteed to succeed. A lock may remain held until cleanup succeeds or the process exits.

If close raises after actually closing, the handle can be cleared, but the exception is still propagated. If close returns without closing, release raises rather than claiming success. Unlock errors remain primary when close also fails; secondary details are best-effort notes. A cleanup-only interrupt is still an error. With an already propagating body error, secondary cleanup interrupts do not replace that body error.

## 2. Related acquisition, context and fork defects
### Acquisition
A failed native acquisition followed by a failed close previously masks the acquisition error and loses the unsuccessful candidate handle. Candidate handles are now retained immediately, failed cleanup is quarantined, and the exact original exception is preserved. Existing contention RuntimeError wording and chained OSError cause are retained. Failed acquisition does not claim lock ownership; close of the candidate descriptor remains the cleanup obligation.

### Context release
A with-body failure previously gets replaced by an unlock/close failure. RuntimeLease.__exit__ now preserves the body exception object and adds best-effort cleanup notes. Without a body failure, release errors propagate normally.

### Fork detach
A failed child close previously loses the inherited handle. Child detach now retains/quarantines it for explicit retry while permanently disabling explicit unlock of that inherited descriptor. This matters because an inherited flock descriptor shares the parent's lock. The child must close its copy, not unlock the parent's lock. The fork callback attempts every registered lease even when one detach fails, then propagates the first failure with secondary notes. Python may report at-fork callback errors as unraisable; quarantine remains the local safety boundary, not a promise that the fork operation itself aborts. Existing real fork/thread ownership tests remain unchanged.

## 3. MT5 initialization cleanup and traceback failures
During connect(), an account/terminal/symbol failure can require native shutdown. The prior cleanup handler catches ordinary exceptions only; a shutdown interrupt/exit can replace the original initialization failure. Even an ordinary shutdown error can be replaced by a failing traceback writer.

Cleanup now preserves the exact original initialization exception across ordinary errors, interrupts, exits and diagnostic failures, with best-effort notes. Existing readiness invalidation and native-session ownership remain intact: failed shutdown leaves _initialized=True and both readiness flags false. A later connect must retry shutdown before native initialization, not initialize a second session. Ordinary existing cleanup traceback output is retained when the writer works. These SDK paths use synthetic interfaces, not a connected terminal or broker.

## Verification and release gates
Only deliver when delivery_gate.json and raw logs confirm the final gates:
- Baseline SHA-256: `ca9d7b20b2e71d1e02ac4b3786c997c84e4f725409f1205c1935fc1aa850ad35`. ZIP CRC, exact membership, 528 payload hashes and 198 prior evidence hashes checked before modification.
- Baseline suite: 3,268 tests passed. New regression file: 32 methods; baseline 24 nonpassing methods and 8 passing controls, zero skips/errors. These are not 24 independent bugs. Patched: 32/32 pass.
- Final source, manifest-only stage and fresh extraction of the exact release ZIP: 3,300 tests each. All retained tests byte-identical except the three build-version expectations. No retained assertions weakened.
- 5,150 retained frozen cases unchanged across baseline/final source/stage: 4,436 replay/recovery cases; 256 serialization cases; 192 reader/probability cases; 266 prior cleanup/publication cases. Intended refusals are included, not counted as approved trading plans. Sizing also matches the independent 288-case Decimal reference.
- New independent ownership/error matrix: 334 cases, all matching the specified reference on final source/stage/final extraction. Baseline matches 71; 263 intended differences: release 108, acquisition 40, detach 8, workers 32, feed 72, callback 3. Composition: 120 release/body combinations; 60 acquisition cases; 10 child-detach cases; 40 shutdown-retry cases; 100 synthetic SDK/diagnostic cases; 4 all-leases callback cases. POSIX and Windows branches use mocks here; the separate regression test uses a real Linux lock with injected release faults.
- Matrix assertions cover exact error identity/cause, handle retention, no-open-on-reuse refusal, confirmed closure, explicit recovery, no inherited explicit unlock, readiness invalidation, blocked reinitialization and no false released=True. Recovery means a later cleanup with injected faults removed; no automatic recovery is claimed.
- Patch script replay into a clean baseline must reproduce every original source/test payload plus the new test file. All modified baseline hashes are checked before replacement begins.
- ZIP contains 532 payloads and one self-excluding manifest. Final CRC, exact membership, archived/staged/extracted byte equality and post-test hashes are checked. Python AST, embedded/standalone JavaScript syntax and direct order_send call search are bounded static gates, not complete security verification.

## Deeper review and unchanged contracts
Reviewed lease acquisition/release, native locking branches, context-manager release, inherited descriptor handling, worker shutdown/admission, launcher ownership callers, and native feed initialize/disconnect sequencing. The existing worker drain/cancellation implementation remains unchanged. Existing filesystem/SQLite cleanup, optional diagnostics, readers, calibration, audit hashing, snapshot ownership, sizing and admission corrections are retained and regression-tested.

This patch intentionally changes the reviewed RuntimeLease and MT5 connect boundaries, not every finally/except or launcher-level diagnostic boundary in the software. Launcher startup/CLI error reporting remains an additional review surface; this audit does not certify preservation of every primary exception at every outer caller. Direct live-order call absence is a bounded source check, not permission to trade.

## Residual limits and next decision
No claim of bug-free software, complete security, profitability, production performance or recovery from every OS/native failure. Close/unlock or diagnostic callbacks can hang; Python does not make them bounded. Secondary notes are best effort. An unclosed handle remains quarantined; no background retry, forced unlock, automatic orphan deletion or rollback is introduced. Existing snapshot/publication durability limits and incomplete external acceptance remain in effect.

The completed environment is Linux/Python with temporary-file fault injection, retained replays and mocked SDK/Windows seams. Authentic broker-data replay and native Windows/MT5 shadow acceptance are still required before enhancements. Do not use test success as trading approval. Back up runtime data, verify the ZIP checksum and extract into a fresh directory rather than overlaying a running installation. Preserve evidence, risk anchors and lock files; do not delete/reset them to bypass a refusal. Hashes establish consistency relative to supplied files, not authenticity or proof of a trade.
