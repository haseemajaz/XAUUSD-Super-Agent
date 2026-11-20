# Deep audit — v2.5.43

## Scope

Follow-up to v2.5.42 backup publication: inspected allocated SQLite handles, ownership binding/guards, schema initialization, read/write transactions, copy source/destination lifetime and paper-ledger construction. No restore implementation exists to certify; coordinated restore remains a manual operational gate. Tests used mocks, controlled failures and temporary SQLite files, not broker credentials, account trades or production history.

## Confirmed failure pattern

The original implementation used rollback and close directly inside except/finally or contextlib.closing. A secondary cleanup exception could replace the original setup, ownership, migration, copy or commit error. A read rollback error could in turn be replaced by close failure. This changes error classification: a research ownership failure may appear as a generic cleanup error rather than the guard that blocked access. The paper constructor already protected ordinary Exception failures, but a secondary BaseException such as KeyboardInterrupt could break the cleanup loop and prevent close from being attempted.

These are reproduced failure-attribution and resource-attempt bugs, not evidence that every such incident corrupts a database. The close methods in the real-file regressions close their native handle before deliberately raising, allowing safe fixture teardown.

## Fix

A small shared helper attempts requested rollback and close once, collecting failures. With an already-propagating primary exception, its identity/type/message and traceback are retained, and secondary action/type/text are attached using Python exception notes. Even broken error text or add_note must not mask the primary. Notes are standard on Python 3.11+, including the user's intended Python 3.12 runtime; note attachment is best effort on older/custom exception implementations.

Without an earlier operation exception, the first cleanup error is raised after all cleanup attempts; later cleanup failures are noted. Thus a failed close after a successful commit is not converted into silent success. Secondary interrupts cannot skip the remaining close attempt or replace a primary interrupt/error; a cleanup-only interrupt still propagates. No transaction-control operation, ownership bypass, automatic retry or restore is added.

Web setup/guard failures use the helper when rejecting a newly allocated connection. Managed scopes own initialized/read/write handles and copy readers/destinations; commits remain explicit in their original locations. Read scopes still request rollback on every exit; write/init/binding scopes request rollback on failure. Binding invalidates verification on primary failure before cleanup. Paper constructor uses the same helper for failure disposal.

## Regression evidence

24 new methods cover setup/guard/read/write/binding/init errors, BEGIN/commit failure, rollback and close failures together, primary KeyboardInterrupt/SystemExit, cleanup-only errors, copy/destination/source failure, paper cleanup interruption, real clear-failure row preservation, no publication after destination-close failure, diagnostic notes and broken secondary-error formatting.

Against v2.5.42, the tests produced 16 assertion failures, 5 skips for the new helper absent in that baseline, and 3 passes. This is a regression outcome count, not 16 independent bugs. All 1,292 current source tests passed. One inherited read-guard regression now asserts the preserved ResearchProfileError rather than the old rollback-error replacement; its cleanup assertion remains. Current-build expectations were advanced to 2.5.43.

## Remaining gates and limits

- Attempted cleanup is not proven successful cleanup. A native failed close can leave a handle/lock alive; rollback failure can leave transaction outcome unknown. This release neither retries unsafe operations nor guarantees OS resource reclamation.
- Exceptions after commit can mean data was committed despite the reported failure. Inspect database/history state before retrying; do not assume failure implies no write. Commit failure itself is not proof of rollback. This pass does not introduce a universal committed-state API or repair every call site's retry policy.
- Exception notes appear in normal Python tracebacks, not automatically in str(error) or concise HTTP/scanner messages. Original error classification is preserved; exposing all notes to clients could leak operational details and is not added.
- Note formatting/attachment is best effort; malformed custom exception classes can prevent notes. Secondary exceptions are intentionally not allowed to override an already-propagating primary or prevent close attempts.
- Atomic backup publication still requires trusted local/same-filesystem hard-link support and fails closed otherwise. Hidden crash orphans are not automatically restored. quick_check is not lineage authentication or coordinated audit/outbox/risk recovery certification.
- Hardware power loss, disk exhaustion, network/special filesystems, large database lock duration, sustained scanner/checker/server contention and every crash boundary remain untested operational scenarios.
- Intended Windows/Python 3.12/Tk/MT5 startup, reconnect/stale data/rollover/DST, forced-kill/WAL/coordinated restore and broker demo/shadow fill comparisons remain prerequisites before strategy enhancements.

Schemas remain web/paper/tracker 4/3/3 and OHLC manifest 1. No new dependency, order execution or strategy expansion. No production certification or claim that all possible bugs are removed. Stop all launchers and preserve coordinated state before upgrading; shared live-MT5 SDK backtesting stays disabled.
