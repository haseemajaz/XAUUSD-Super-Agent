# Deep stabilization audit — v2.5.89

## Outcome
Continued from the exact delivered v2.5.88 ZIP. Reproduced and corrected related cleanup-error masking and optional diagnostic/publication failures. The existing reader, calibration, warning-reservation and audit/export serialization corrections are retained. Research/paper software only; enhancements remain paused.

## 1. File cleanup can erase the original operation error
### Reproduction
Inject a replacement/fsync failure into atomic JSON writing, atomic text writing, snapshot byte publication or tracker legacy-backup creation. Also deny removal of the temporary/partial-backup file. The prior finally/except cleanup raises the unlink failure instead of the original operation error. A secondary KeyboardInterrupt can similarly replace an already propagating primary exception. The failure is reproduced with deterministic fault injection, not claimed to be a naturally observed production incident.

### Correction
Capture the operation's own primary exception explicitly, rather than inferring it with sys.exception(), which could see an unrelated caller-handled exception. The shared temporary-removal helper preserves that exact primary object and adds best-effort secondary notes. Hostile secondary error formatting and add_note failures cannot replace the primary. Without an operation primary, cleanup-only failures remain errors; this is not silent-success cleanup. Failed writes retain the prior destination bytes. Cleanup is attempted, not guaranteed: permission failures may leave hidden temporary files or partial migration backups for investigation.

## 2. Backup cleanup warnings can mask a copy failure or misreport success
### Reproduction
Deny unlink of the SQLite backup staging file, then make its warning handler raise OSError/RuntimeError. The prior cleanup can replace an original failed-copy error; it can also raise after a validated final backup was already published. A raised warning stops the loop before WAL/shm/journal suffix cleanup is attempted. Error-to-text conversion can fail before the warning call too.

### Correction
Attempt every suffix (main stage, -wal, -shm, -journal). Preserve an existing copy/publication error, including interrupts, and record secondary cleanup/diagnostic failures as best-effort notes. Ordinary warning/formatting errors do not turn a validated published copy into a reported backup failure. With no original error, cleanup/diagnostic interrupts and exits are deferred until all suffixes have been attempted, then propagated; they are not silently swallowed. Active-transaction refusal, standalone conversion, quick_check, fsync, atomic no-overwrite link publication and protected destinations remain unchanged.

A failure/interrupt can still occur after publication. The existence of a final target must be checked before retrying; no rollback/unlink of a valid published backup is attempted.

## 3. The same diagnostic gap exists in optional mirrors and retention
A compatibility-mirror write error followed by a warning-handler error causes export_to_json to raise despite a valid authoritative bundle, and prevents later mirrors from being attempted. Retention stat/unlink warning errors can likewise misreport a valid new backup as failed. A custom exception whose __str__ raises reproduces a related formatting failure before logging.

Ordinary diagnostic formatting/logging errors are now best-effort only at these three optional publication sites. Export still returns the mirror warning list and continues subsequent mirrors after ordinary warning failures. Retention continues to protect the new backup and refuses invalid mandatory conditions. Interrupts/exits still propagate rather than continuing all optional work. Mandatory authoritative writes, backup copy/validation/publication errors, scanner/admission validation and the public warn_rate_limited helper's propagation contract are not weakened.

## Completed-gate requirements
Only deliver when delivery_gate.json and raw logs confirm all final gates:
- Baseline ZIP SHA-256: `bdf19afe7d331a61acb2490371dc5c9a2deec0b0bab29546bc6a0d8725c5a799`. ZIP CRC, exact membership, 524 payload hashes and 182 previous evidence payload hashes verified before modification.
- Baseline suite: 3,223 tests passed.
- New tests: 45 methods. Against baseline, 35 nonpassing methods, 10 passing controls, no skips (29 failure entries, 6 error entries). These are not 35 independent bugs. Patched: all 45 pass.
- Final source, manifest-only stage and a fresh extraction of the exact release ZIP: 3,268 tests each. Retained test files remain byte-identical except three build-version expectation updates; no retained assertions are weakened.
- 4,884 prior frozen scenarios unchanged between baseline, final source and stage: 4,436 retained replay/recovery scenarios, the prior 256 serialization scenarios and the prior 192 reader/probability scenarios. Intended refusals are included, not counted as approved trading plans. Diagnostic/recovery/serialization/reader outputs match their independent references; sizing matches the retained high-precision Decimal oracle.
- Independent new fault matrix: 266/266 contract matches on source, clean stage and final extraction. Baseline matches 87; there are 179 intended differences: 72 atomic-cleanup cases, 35 SQLite-cleanup cases, 36 mirror diagnostic cases and 36 retention diagnostic cases. The other 87 scenarios remain unchanged. Composition: 96 operation+cleanup atomic cases; 18 cleanup-only cases; 48 SQLite backup cleanup cases; 48 mirror cases; 48 retention cases; 8 ordinary valid controls.
- Fault tests check original exception identity, best-effort notes, preserved old destination bytes, suffix-attempt completeness, valid published backup contents, valid authoritative exports, warning-list return, protected old backups and cancellation behavior. When a deletion is deliberately denied, an orphan is expected rather than falsely claiming cleanup succeeded.
- Exact patch replay against a clean baseline must reproduce all modified source/test payloads and the new test file. Baseline hashes are checked before patch replacements.
- Final ZIP: 528 payloads and one self-excluding manifest; CRC, exact membership and post-test payload hashes verified. Python AST and JavaScript syntax checks plus direct order_send call search are bounded static gates, not security certification.

### Test-harness clarification
The initial fault-matrix reference assumed the warning handler was invoked even when converting the cleanup error to text failed first. The reference branch was corrected to reflect the independently stated best-effort-formatting contract; no production correction or retained-test relaxation was needed for that discrepancy. Final scripts and reference outputs use the corrected branch. Earlier intermediate replay output is not substituted for the final-source comparison gate.

## Deeper review and unchanged contracts
Reviewed app_paths, snapshot byte publication, tracker legacy-backup cleanup, SQLite resource cleanup, SQLite backup publication, optional research mirrors, backup retention, runtime lease release and runtime worker shutdown. The existing managed SQLite connection helper already preserves primary failures and remains unchanged. Runtime lease/fork ownership, worker cancellation/admission and shutdown-draining semantics were not changed without a new reproduction. Existing audit/reader/calibration code is unchanged and covered by retained regressions and frozen matrices.

## Residual limits and release decision
This bounded pass does not certify complete correctness, security, performance, absence of bugs, or recovery from every filesystem/native cleanup failure. Cleanup may leave orphan files; note delivery can fail on custom exceptions. No automatic orphan scavenging, migration, historical evidence repair, rollback of published output or restart/retry policy is added. Custom warning handlers may hang; this does not make them bounded. Some downstream close/unlock failures and database-internal/diagnostic JSON paths keep their existing contracts. Atomic writers can still raise a cleanup-only error after a publication boundary; inspect the destination rather than assume nothing was written. There is no multi-file transaction or hardware power-loss certification.

The tests use Linux, temporary files, injected faults and existing mocked MT5 interfaces. Authentic broker replay and native Windows/MT5 shadow acceptance remain open gates before enhancements. No broker fill, profitability, full security audit or production performance certification was performed. Hashes show consistency relative to supplied content, not authenticity or proof of a trade. Back up runtime data and extract into a fresh directory rather than overlaying a running installation. Preserve unreadable evidence and suspected orphan files for investigation; never delete evidence or reset risk anchors to bypass a refusal.
