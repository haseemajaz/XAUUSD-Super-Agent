# Deep audit — v2.5.38

## Scope and findings

Reviewed registered runtime workers, request drain hooks, runtime lease ownership, scanner cooperative cleanup and completed-cycle publication. The confirmed fixes are bounded to RuntimeWorkers coordination; this pass does not certify every scanner, server or broker path.

The original shutdown code set closing state but ran stop callbacks outside any shutdown-operation lock. Two callers could therefore run cancellation concurrently. A fast second callback could drain/release the lease while a first callback was still doing work. A reentrant stop callback could similarly complete an inner shutdown and release ownership before its outer cancellation had ended. Event-driven synthetic tests and a real POSIX RuntimeLease contention test reproduce these cases.

A coordinator lock now covers cancellation, drain and release. A condition-protected owner distinguishes reentrant calls, which return False without recursion. Registered workers also return False instead of waiting behind an active coordinator that may join them, avoiding a worker/coordinator wait dependency introduced by serialization. Contending external callers share their caller-supplied wait budget with subsequent draining; successful release is idempotent and invokes stop/close once. Failed stop, KeyboardInterrupt, timeout or failed close leaves a retryable coordinator state and never manufactures a successful release.

Timeout validation previously allowed enormous finite values or huge integers until native waits/float conversion could overflow after shutdown state was touched. Values now must be within the platform threading wait range before any closing/cancellation side effects. Worker registration previously accepted a noncallable target, making start appear successful while the new thread failed later. Targets and diagnostic names now fail at registration when malformed.

## Tests and evidence

15 added regression methods cover competing and reentrant callbacks, real lease exclusion, concurrent successful callers, stop/BaseException/close retries, timeout bounds, invalid targets/names, registered worker self-drain, active requests and stuck workers. On v2.5.37 these methods produced 17 assertion failures and 3 errors across subcases; these are test outcomes, not 20 independent bugs. Existing release/lease/fork/request/scanner/server suites remain intact apart from current-build identity assertions.

All 1,174 source tests passed. The new race suite also passed 50 fresh repetitions (750 synthetic test executions). This is bounded regression repetition, not a production MT5 soak test. Syntax, clean staging and extracted-archive QA are recorded in VALIDATION_REPORT_v2.5.38.txt and the release handoff. No forced worker termination, order execution or strategy enhancement was added.

## Remaining limitations and required work

- Callback duration and lease close duration are not forcibly interruptible. Stop callbacks must request cooperative cancellation quickly, avoid blocking dependency cycles and be idempotent for explicit retries. TIMEOUT_MAX is platform-dependent.
- False is not a successful shutdown and does not authorize lease release or scanner restart. Do not delete/unlink the lease file or bypass worker ownership. A failed cancellation may need operator investigation before retry.
- Balanced request accounting and registering every relevant worker remain caller contracts. Child processes, unmanaged threads and valid worker targets that later throw arbitrary exceptions are not supervised by this change.
- This audit retains the existing freshness/publication masking contracts; it does not certify broker quote finality, market-calendar correctness, all UI fallback paths or native Tk shutdown.
- OS process exit releases locks but does not prove coordinated SQLite/audit/tracker state is durable. Intended Windows/MT5 shutdown/reconnect/rollover/DST and stale-feed testing, frozen-signal/demo-fill comparisons, sustained concurrent operational soak, forced-kill/WAL and backup recovery remain necessary before enhancements.

Schemas remain web/paper/tracker 4/3/3 and OHLC manifest 1. Historical data, ownership bindings, audit chains and risk anchors are untouched. Stop launchers and preserve/back up the full coordinated state before replacing code. Live shared-MT5 SDK backtesting stays disabled. No profitability, production certification or claim that all possible bugs are removed is made.
