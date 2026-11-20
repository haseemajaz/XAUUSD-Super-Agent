# Deep maintenance audit — v2.5.28

## Scope and baseline
This pass audits startup/shutdown ownership, fork inheritance, background writers and shared MT5
connection lifecycle. It is not a strategy-performance or profitability analysis. Exact delivered
v2.5.27 ZIP SHA-256 was verified as
`fa65ecfb5e6dea162139deb6f8d31dd5e81238fd0f13f21cccdf513ad8f76934`.
ZIP CRC and all 263 payload hashes passed; the unchanged baseline suite passed 784 tests.

## Reproduced / traced defects
1. A real POSIX fork reproduction acquired the parent's lease, called inherited `close()` in the
   child, then successfully acquired a competing lease while the original parent remained alive.
   flock unlock operates on the inherited shared open-file description. Child reuse also returned
   success merely because the inherited Python handle was non-null.
2. The server's module-level database block called init_db/research binding and started an exporter
   before the main launcher's lease acquisition. A losing second launcher could therefore perform
   database startup/migration work before being rejected. This was traced directly in the baseline.
3. The later atexit lease-close registration executed before the earlier cancellation registration
   (LIFO). There was no worker join around app.run exit. HTTP maintenance requests and daemon workers
   could still be writing when ownership was made available to another launcher.
4. Web scanner connection-phase returns bypassed the bottom-of-loop disconnect. A successful connect
   that coincided with cancellation could return without cleanup. The new regression executes this path.
5. The console signal handler disconnected MT5 and closed the ledger from inside an interrupted scan,
   then exited; disconnect failure skipped ledger cleanup. Normal start/loop failure lacked finally
   cleanup. Reentrant resource closure can invalidate a connection before interrupted work unwinds.
6. Live history backtesting created another MT5Feed inside the scanner process and disconnected it.
   MT5Feed wraps the process-global MetaTrader5 SDK initialize/shutdown calls; separate Python objects
   do not create independent terminal sessions. This cross-path interference is a code-path finding,
   not a reproduced Windows/broker outage. The unsafe live operation is blocked, not reimplemented.

## Corrections and boundaries
RuntimeLease serializes acquire/close, records owner PID and detaches child-inherited descriptors
without LOCK_UN. A weak registry and at-fork callback prevent inherited descriptors from unnecessarily
extending ownership. PID checks also defend fallback access. Lock files remain in place; deleting
one can create split ownership. Existing simulated Windows byte-range and subprocess-crash tests remain.

RuntimeWorkers gates worker starts and Flask request admission, registers started threads under the
same condition lock, rolls back failed starts and drains living workers plus request reservations.
Shutdown closes admission before cancellation and uses one deadline. Timeout, a living calling worker,
an active request or a stop-callback failure prevents lease release. Shutdown can be retried after
work exits; no thread/native call is force-killed. Cross-PID use is rejected before touching inherited
condition locks. Dead worker registrations are pruned at later starts, never living workers.

Web import sets database availability false and starts no database migration/exporter. Explicit
serialized startup acquires ownership before initialization/binding, tracker recovery and worker start.
Failure requests cancellation and drains whatever was started. The main launcher wraps serving in
finally and registers only the draining owner for atexit. Request teardown releases reservations even
when a route raises; new requests receive 503 once draining starts. Imported hosts must explicitly
initialize and own shutdown. Import may still create data directories through existing module path
helpers; this is not a claim of absolutely zero import-time filesystem effects. Multi-worker WSGI
forking is unsupported; do not fork an initialized live runtime.

Console signals set plain flags only. They never close resources, exit or acquire an Event lock
inside the signal handler. Bounded idle polling notices cancellation without waiting the full scan
interval. Actual scan/SDK work must unwind first. Start finally independently attempts feed disconnect
and ledger close, reports cleanup errors and invalidates cached GUI authority. Cleanup is idempotent,
not a guarantee that a failed hardware disconnect succeeded. Web scanner uses a finally covering the
connection/retry phase and main loop. Existing disconnect-error reporting still executes correctly.

Live-server backtest initiation is intentionally refused with HTTP 409; its UI no longer tells users
to reconnect MT5 to solve that refusal. Saved legacy results remain viewable. research_backtest.py uses
saved CSV history and writes a separate report; it is not automatic import into the legacy web page.
The old internal computation remains unexposed pending a proper isolated-history implementation.
This is a compatibility restriction, not a new backtest or performance enhancement.

## Regression evidence
32 new tests cover real POSIX child close/reuse, concurrent lease acquire, unlock-error descriptor
cleanup, worker/request drain and timeout retention, late admission, request wakeup/balance,
thread-start rollback, stop failure, self-worker shutdown, invalid timeout and cross-PID rejection;
startup ordering, competing/duplicate/concurrent startup, DB/recovery/module failure; actual server
import with asserted-zero init/thread-start calls; actual Flask request exception teardown/503 admission;
backtest refusal; connection-phase cancellation and console signal/cleanup failure/idempotence/finally.
Existing launch-order and disconnect fixtures were adapted to the explicit startup/finally seam.

Tests run on Linux Python 3.13, with isolated Flask 3.1.3 QA dependencies and Node available.
Real fork/flock, subprocess, threaded and Flask fixtures execute; Windows locking is simulated by
existing tests. No real Tk/MT5 broker connection, native Windows start or order placement occurred.
Validation report records source/staged/package suites, syntax, execution-marker scan and release hashes.
Schemas are unchanged: web 4, paper ledger 3, tracker 3. Ownership/history/risk metadata are preserved.

## Remaining enhancement gates
- Intended Windows/Python 3.12/Tk/MT5 broker shadow start/stop/reconnect, rollover/DST, stale feed,
  spread spikes and demo-fill comparison remain mandatory. Synthetic tests are not that validation.
- Stuck native calls cannot be safely force-killed as Python threads. A timed-out drain retains the
  lease only while this process lives; OS process termination releases it. Back up/recover coordinated
  SQLite WAL, tracker and audit state before restarting. Native abrupt-kill behavior remains untested.
- GUI notification/alert and UI threads are not a supervised native Tk lifecycle; cached decisions
  are invalidated, but real GUI teardown and notification permission tests still need Windows.
- External callers bypassing launcher/start_runtime and registered worker/request APIs are outside
  this ownership protocol. Use one runtime per output directory; never delete locks to bypass guards.
- Whole-system file/audit/ledger effects are not a distributed transaction. Shutdown after a committed
  side effect does not roll it back. Forced crash/recovery and long concurrent broker soak remain gates.
- Restoring live MT5 history fetch requires proper process isolation or a fully coordinated SDK owner;
  independent MT5Feed objects are insufficient. Live backtesting remains disabled in this release.
- No formal security proof, calibrated trading probability, profitability, bug-free or production-ready
  claim is made. No automatic order-execution capability was added. Keep enhancements paused.
