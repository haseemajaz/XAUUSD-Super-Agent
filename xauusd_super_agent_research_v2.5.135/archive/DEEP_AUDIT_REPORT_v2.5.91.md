# Deep stabilization audit — v2.5.91

## Outcome and scope
Continued from the supplied v2.5.90 release ZIP (SHA-256 `91bccbf978ce6d6de31d83d8910e6f271e0f5233ffd633ec1cb46b0866b06c90`). Verified its CRC, exact archive membership and all 532 manifest-listed payloads, plus all 217 files listed by the supplied prior evidence hash inventory. Hashes establish consistency with the supplied files, not authenticity.

This patch corrects reproduced launcher/scanner cleanup defects. No strategy, sizing, risk limits, dependencies, database schemas, runtime data, or persisted evidence are changed. This is a downloadable research-software release, not an update to an installed system. Enhancements remain paused.

## 1. Scanner cleanup could abandon later resources
`XAUUSDScanner._close_resources()` previously caught only ordinary resource exceptions and then called an unguarded traceback writer. A failed writer could skip ledger close and dashboard invalidation. A cleanup interrupt or exit could do the same directly. This also meant an explicit cleanup retry might need to close resources that were unnecessarily skipped on the first attempt.

The corrected routine attempts feed disconnect, ledger close and dashboard invalidation in order, even when another cleanup action or diagnostic raises. Only successful actions enter `_cleanup_completed`; a failed action remains available for explicit retry. Previously completed actions are not repeated. A missing resource is still a completed no-op, and a false-valued dashboard retains its previous no-op behavior.

Ordinary resource failures retain the established `False` result and retry obligation. Ordinary diagnostic failures cannot skip remaining cleanup or change that result. Cleanup-only interrupts/exits are re-raised after all three attempts; the first such interruption wins, with best-effort secondary notes. This does not force cleanup to succeed or bound a native call that hangs.

## 2. Construction/start and CLI cleanup could mask primary failures
The scanner constructor called resource cleanup from an exception handler without protecting the original error from cleanup interrupts or diagnostic failures. `start()` used nested `finally` blocks, so restoration or resource-cleanup errors could replace a loop or signal-installation error. The scanner CLI likewise used a bare `finally: lease.close()`.

Construction and start now preserve the exact original exception object. Start still attempts signal restoration before resource cleanup. If no body error exists, a cleanup-only error is not silently swallowed; the first cleanup error that escapes its action is propagated after both actions are attempted. Secondary notes use the existing defensive formatter, including hostile exception text or note writers.

The scanner CLI uses the existing `RuntimeLease` context manager for exit-handler registration and scanner execution. This retains the existing acquisition/refusal behavior and v2.5.90 lease quarantine/retry semantics while preserving a body or registration error if close also fails.

The server CLI now preserves an app-run error if worker shutdown or its shutdown diagnostic also raises. A cleanup-only error still propagates. This change does not close a lease directly while workers might be active.

## 3. Failed signal restoration lost its retry obligation
The previous restoration routine emptied `_signal_handlers` before attempting restoration and forgot failed entries. An unguarded traceback could also stop restoration of the remaining signal.

Restoration now attempts every saved signal, retains failed entries in their original installation order for explicit retry, and prevents ordinary traceback failures from aborting the remaining attempts. Interrupts/exits still propagate after the attempts. An externally replaced handler remains untouched and is no longer an obligation for this scanner. Retrying restoration must be done in an appropriate thread; this does not permit Python signal registration from a non-main thread.

## 4. Server startup cleanup was incomplete and could hide the startup error
`_start_runtime_locked()` constructed its worker coordinator and registered its exit hook before entering its startup cleanup guard. A failure at either handoff could leave the acquired lease without an immediate cleanup attempt. Later startup failures called cancellation and worker shutdown sequentially without guarding either; cancellation could skip shutdown, or shutdown could replace the original error.

Construction/exit-hook registration are now inside the guarded region. On failure, cancellation is attempted and then ownership cleanup is attempted, independently. Before a coordinator exists, cleanup is `lease.close()`. Once a coordinator exists, cleanup is its `shutdown()` only: no direct lease release bypasses worker draining. The original startup error is re-raised exactly. A failed/incomplete drain retains the coordinator and its ownership/retry state. This does not promise that a repeated failing stop callback will release ownership.

## Verification
The external `delivery_gate.json` and raw logs in the companion evidence ZIP are the completed gate record. The delivery script refuses to create a passing gate unless all required checks succeed.

- Dependency-complete baseline: **3,300 tests passed**. The first attempt was blocked by missing declared Flask dependencies; Flask, Flask-CORS and SciPy were installed in the audit environment only. Project requirements were not changed.
- New regression file: **36 test methods**. On unchanged v2.5.90: 27 assertion failures, 4 errors and 5 passing controls. These are 31 nonpassing methods, not 31 independent bugs. On patched source: all 36 pass.
- Final source, clean manifest-only stage and fresh extraction of the exact delivered release ZIP: **3,336 tests passed each**. Retained tests are byte-identical except build-version literal updates in three existing test files. No retained assertions were relaxed.
- New contract matrix: **728 cases**, all matching the expected contract on patched source, stage and final extraction. Unmodified baseline matches 74; the 654 differences are intentional. Composition: 500 resource/diagnostic/retry cases, 64 start/body/cleanup precedence cases, 64 signal restore/retry cases and 100 server handoff/cancellation/cleanup cases. Expected rows are specified from failure modes, not copied from patched output. The same expected rows apply to baseline and patched code.
- **5,484 retained scenarios unchanged** between the current-environment baseline and final source/stage: 4,436 replay/recovery cases, 256 serialization cases, 192 reader/probability cases, 266 cleanup/publication cases and 334 lease/native-initialization cases. Intended refusals are included; these are not counts of approved trading plans.
- Sizing replay also matches the independent **288-case Decimal reference**. Retained diagnostic/recovery and four older matrices match their respective references.
- The new regression file includes a real Linux lease-contention/recovery check. CLI tails and scanner/server fault seams execute the actual parsed source methods/blocks with test doubles; they are not native Windows or connected-MT5 acceptance tests. Existing real import, Flask and native-lock tests are retained.
- Offline patch replay checks all modified input hashes before writing and reproduces every original payload plus the new regression file exactly. Release documents are distributed directly, not written by the patch script.
- Final ZIP: **536 payload files plus one self-excluding manifest**. CRC, duplicate-free exact membership, every payload hash and archived/staged/extracted equality are checked. Manifest checks are repeated after tests. Python AST and embedded/standalone JavaScript syntax checks, and a bounded direct `order_send` call scan, are included.

## Deeper review and remaining limits
Reviewed the scanner constructor/start coordinator, resource completion bookkeeping, signal install/restore, scanner CLI lease scope, server ownership handoff, cancellation/drain sequencing, CLI shutdown and the existing RuntimeWorkers/RuntimeLease boundaries. The worker-drain algorithm, native feed implementation, lease implementation and all trading/risk calculations are unchanged.

**Material existing contract remains:** ordinary scanner resource-cleanup failures return `False`; `start()` does not promote that status to an error, and its outer launcher does not make lease release contingent on successful MT5/ledger cleanup. A failed ordinary native disconnect can therefore leave an unresolved session cleanup obligation even though the scanner loop ended. This patch preserves that established behavior rather than claiming an end-to-end shutdown guarantee. A future ownership design change should specify resource lifetime and explicit retry/release policy across both launchers before changing it.

Other outer diagnostics, the server background scanner's disconnect-finally boundary, exit-time callbacks, banner printing, and signal-handler installation atomicity are not comprehensively hardened by this patch. The report does not certify that every primary exception is preserved everywhere. Signal registration or native operations can fail after side effects; only observable success/error bookkeeping is covered. No forced unlock, automatic file deletion, background retry, state reset, evidence rewriting or automatic recovery is introduced. Cleanup can hang or keep failing. Errors/notes are best effort and not durable audit records.

An initial draft of the new matrix reset a mock's zero outbox-drain return value, creating a test-harness loop and resource-limit terminations. That harness setup was corrected before accepted runs; it was not a software defect or a passing gate. Raw initial environment and intermediate suite logs are retained separately from the final passing logs.

Authentic broker-data replay and native Windows/MT5 shadow acceptance remain open. Also unresolved are comprehensive security/performance testing, real OS/native cleanup fault coverage and trading profitability. Successful bounded tests do not establish bug-free, production-ready or live-trading-safe software.

## Installation and next decision
Back up runtime data, verify the separate ZIP checksum, and extract into a **fresh directory**. Do not overlay a running installation, delete lock files, reset risk anchors or discard evidence to bypass a refusal. Review incomplete cleanup and retained ownership before restarting in the same process. Preserve the attached previous release and evidence as the baseline.

Do not start enhancements or live deployment on the strength of this release. Next: resolve the end-to-end resource/lease shutdown contract, then complete authentic broker replay and native Windows/MT5 shadow testing in the target environment.
