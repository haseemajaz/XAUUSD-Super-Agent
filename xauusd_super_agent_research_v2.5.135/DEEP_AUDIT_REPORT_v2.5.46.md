# Deep audit — v2.5.46

## Scope and source recovery

Reviewed how the paper scanner and trade checker consume v2.5.45 ledger quarantine, publish failure status and report error closures. The workspace required recovery from the delivered v2.5.45 archive; its SHA-256 and all manifest payload checksums were verified before extraction. Existing Flask test dependencies were restored only in the QA environment. Tests use actual compiled scanner methods with controlled SDK/GUI mocks and synthetic temporary SQLite histories; no broker orders or production account data were used.

## Confirmed findings

1. The paper loop caught every ordinary exception as retryable, including LedgerUnavailableError. A standalone baseline reproduction showed one backoff call and _stop_requested=False after a quarantined-ledger failure. No explicit fatal propagation informed start()/the CLI that this instance could never recover. The current baseline did not force SDK reconnect for generic errors; the defect is repeated loop retry, not an invented reconnect call.
2. Native late commit/rollback failure retains its original error type. Detecting only LedgerUnavailableError would miss that first fatal cycle unless the scanner can inspect the ledger's in-memory state independently of closed SQLite.
3. Dashboard invalidation and health reporting in the exception handler could themselves raise, replacing the original scan/ledger failure or bypassing its remaining handling. Generic resource cleanup also replaced the displayed fatal reason with 'Scanner stopped'.
4. Invalid-side and invalid-geometry checker branches persisted ERROR closures but returned no corresponding event. A standalone baseline reproduction returned [] while SQLite status was ERROR. The caller's console event stream therefore omitted a confirmed transition. The defensive invalid-risk branch used the same omission pattern.

## Fix and behavior

Ledger availability is exposed as a read-only property protected by its lock, with no SQL or flag reset. The loop checks this status when handling an ordinary exception and also recognizes the typed unavailability error. Quarantine, failed/malformed status inspection or failed diagnostics are fatal. Stop flags are set before fatal diagnostics; cancellation event failure is noted and cannot permit another cycle. The original exception is propagated; start() then follows its existing handler-restoration and resource-disposal finally path, and an ordinary fatal CLI exception does not return success.

Dashboard invalidation, health reporting and console traceback handling are independently guarded. Secondary diagnostics/interrupts are best-effort exception notes, not replacements for the primary error. A diagnostic failure halts instead of continuing with a potentially stale view or untrustworthy health status. Healthy-ledger errors with successful diagnostics still follow the existing five-second backoff and do not force SDK reconnect. Original primary KeyboardInterrupt retains the existing cancellation route.

The scanner records original fatal error and a specific stop reason in memory. Dashboard cleanup uses that reason rather than obscuring it with generic stop text. It does not guarantee a functioning Tk window when invalidation/rendering itself fails.

Checker ERROR events are appended only when close_trade confirms success. Rejected/duplicate/stale closes produce no success event, and close exceptions propagate without manufacturing an acknowledgement. Invalid-side, geometry/peaks and repeated-close cases are covered with real SQLite rows; the defensive zero-risk branch is aligned with the same acknowledgement rule. Existing stop/target/expiry and quote-watermark logic remains unchanged.

## Regression evidence

25 new methods cover typed and original-error quarantine, no backoff/account/checker/dashboard-update work after fatal handling, healthy retry, failed/interrupting diagnostics, status inspection/malformed status, failed stop event, console-only mode, real unavailable/closed status, start/finally handler/resource cleanup, preservation of fatal GUI reason, retryable ordinary cleanup failures, confirmed invalid-side/geometry/peak closures, rejected closes, propagated close errors, one-time reporting and durable outbox agreement.

Against recovered v2.5.45: 19 assertion failures, 2 errors and 4 passes across 25 methods; no skips. These are regression outcomes, not 21 independent bug counts. Standalone reproductions confirm fatal retry and missing persisted-error event directly. All 1,366 current source tests passed. No inherited behavioral assertion was relaxed; only current-build expectations advanced to 2.5.46. Syntax/clean staging/extracted archive evidence is recorded separately.

## Compatibility and remaining gates

- Fatal handling is for the paper scanner's ordinary exception route and built-in ledger protocol, not a universal policy for web SQLite failures, all private callers or OS/native signal boundaries. Primary KeyboardInterrupt retains cancellation semantics; arbitrary native cleanup BaseExceptions may still affect exception attribution outside this handler.
- Custom ledger integrations should expose unavailable_reason as None or a nonempty string, or raise typed LedgerUnavailableError. Missing optional status is compatible, but cannot diagnose an untyped original failure in an unknown custom adapter. Malformed/raising status fails closed.
- Diagnostic notes are best effort and require standard Python exception-note support. Broken custom formatting/notes or console I/O cannot guarantee a readable message. Stop flags remain the safety boundary; UI rendering/disposal is not certified.
- A fatal stop is not proof that failed commit work was rolled back. Inspect persisted trades/signals/outbox/audit/risk state before explicit reopen/retry. No automatic repair, state reassignment or broker reconnect permission recovery is introduced.
- A checker tick can apply multiple separate ledger transactions. If a later trade fails, earlier durable transitions may exist even though the caller receives an exception rather than a complete event batch. The outbox remains evidence; this pass does not make an entire tick atomic or certify coordinated recovery.
- Quarantine remains per instance; privileged raw ledger.db access, other processes and private helpers are not a security sandbox. Native close is best effort and can retain locks. Existing runtime leases/trusted paths remain necessary.
- Atomic backups still require trusted local/same-filesystem hard-link support. Hidden stages are not completed backups or automatic restore inputs. Structural integrity checks are not cross-file lineage authentication.
- Native Windows/Python 3.12/Tk/MT5, reconnect/stale/rollover/DST scenarios, sustained scanner/checker/server contention, hardware power loss, forced-kill/WAL/coordinated restore and intended broker demo-shadow comparison remain outstanding prerequisites before enhancements.

Schemas remain web/paper/tracker 4/3/3 and OHLC manifest 1. No new dependency, strategy expansion, order execution or production certification. No claim that every possible bug is removed. Stop all launchers and preserve coordinated runtime state before upgrade. Shared live-MT5 SDK backtesting stays disabled.
