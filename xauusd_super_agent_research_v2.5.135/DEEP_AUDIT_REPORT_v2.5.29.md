# Deep maintenance audit — v2.5.29

## Scope / verified baseline
This pass checks failed construction, resource cleanup/retry, scanner start/signal ownership and
MT5 readiness/history-request boundaries. It is not a profitability or strategy-enhancement pass.
Delivered v2.5.28 ZIP SHA-256 verified:
`df6a6b5f8b3fe6448d3d53b8a08160092f17893009477e9c52c603f5b864d06d`.
All 268 payload hashes and ZIP CRC passed. Baseline source passed 816 tests.

## Reproduced / traced issues
1. A mocked successful SDK initialization followed by a real feed symbol-resolution exception
   left _connected=True with zero SDK shutdown calls. Other post-initialization observation or
   cancellation failures similarly lacked a feed-local construction/connection cleanup boundary.
2. A mocked shutdown exception left both _connected and _symbol_ok=True. Repeated initialization
   failures could likewise finish with pre-existing readiness flags still True. These are direct
   Python reproductions using the production feed class, not a claimed native broker incident.
3. The baseline scanner constructor opened a ledger before checker/drift/portfolio/health setup.
   Injecting a checker failure produced zero ledger.close calls. A constructor that never returns
   cannot reach start() finally. Early feed allocation and later validation failures had the same gap.
4. The ledger read PRAGMA user_version outside its construction try block. Injected SQLite failure
   there produced zero close calls; an actual malformed SQLite file is now tested. Exception-only
   migration cleanup also omitted KeyboardInterrupt/SystemExit-style initialization interruption.
5. Baseline scanner construction installed SIGINT/SIGTERM handlers, and successful stop left the
   stopped scanner's bound handler in the process. Embedded non-main-thread construction also raised
   from signal.signal after allocating resources. Installation/restoration needed lifetime ownership.
6. Scanner start could be called again after cleanup; _resources_closed then skipped a second cleanup
   while the start path could reconnect MT5 and use an already closed ledger. Concurrent starts had
   no admission gate and could close resources still owned by another start.
7. Cleanup marked the entire instance closed before knowing which close succeeded, so a later retry
   could not recover a failed feed close. GUI invalidation could also throw and mask an original failure.
8. Feed constructors accepted invalid retry/symbol inputs. History arguments were checked after
   connection or not checked: unknown timeframes returned None, invalid bar counts reached SDK calls,
   text "False" selected closed bars by truthiness, and missing/invalid tick ranges could trigger MT5
   connection before refusal. Missing pd.NaT bounds were not explicitly checked.

## Corrections
### Feed connection state
Feed configuration requires nonempty string symbol and positive integral retry count (not boolean).
Successful native initialize creates a local cleanup obligation. Connection/observation/resolution
exceptions and BaseException interruption try to clean it, preserving the original exception if cleanup
also fails. Unavailable terminal/account retries close an initialized session before trying again.
A new connect first resolves an outstanding cleanup obligation and resets connection/symbol readiness.

Disconnect invalidates readiness before native cleanup. If shutdown raises, local initialization
ownership stays recorded for a retry; a later connect cannot proceed to initialize while cleanup still
fails. Successful disconnect is idempotent. A never-initialized disconnected feed no longer invokes
global SDK shutdown. Health-query exceptions invalidate connection/symbol readiness and propagate.
No-symbol connection behavior remains connected-but-symbol-unready, with existing symbol retry gates.

These local flags are not broker authentication or independent native-session handles. MetaTrader5
still uses process-global state. Multiple feed owners can interfere; the v2.5.28 live backtest refusal
remains intact. Successful shutdown/initialize return values cannot be hardware-verified by this mock.
If initialize itself raises before reporting success, native partial allocation is unknown; real SDK
integration/abrupt interruption must still be tested. Stuck native calls cannot be safely thread-killed.

### History requests
Before touching connection state, get_ohlcv requires a configured timeframe, positive integral bar
count and a genuine Python bool for closed_only; bars are normalized to int. Invalid requests now
raise ValueError explicitly. The default remains closed position 1; explicit False uses forming
position 0. Tick ranges reject booleans, missing/NaT, naive timestamps and non-increasing ranges before
connection. Valid aware offsets are normalized to UTC for the SDK. Existing downstream OHLC/tick
geometry/freshness/provenance validation remains necessary; argument validation is not data validation.

### Scanner construction and lifetime
Resources are initialized to absent before construction. Any construction exception/interruption
attempts cleanup of only allocated resources; it cannot depend on an object successfully returning.
Cleanup does not hide an original error behind a missing attribute or GUI invalidation failure.
Completion is tracked independently for feed, ledger and cached GUI invalidation. Failed steps are
reported and can be retried explicitly; successful steps are not repeated. Cleanup immediately marks
the instance nonrestartable, even if a native cleanup attempt remains uncertain.

Start admission is serialized, explicitly single-use and rejects a second/concurrent call before it
can connect or close resources belonging to the accepted start. Process signals are untouched during
construction. Main-thread start records previous handlers, installs cooperative flag-only handlers
and restores them in finally, including partial-install failure. A host replacement is not overwritten.
Background starts do not mutate process-wide signal handlers; the embedding host must own shutdown
and the directory lease. Previous signal semantics resume after normal scanner lifetime, unlike a
permanently installed stopped scanner callback. Restoration errors are reported, not certified away.

### SQLite construction
Row-factory/version inspection, compatibility rejection, backup and migration are all inside the
cleanup boundary. Any BaseException closes the opened connection; cleanup exceptions are reported
without replacing the primary initialization error. Newer schema rejection, backup-before-migration
and 4/3/3 web/paper/tracker schemas are unchanged. A malformed input file remains byte-for-byte intact
in the regression; this is not a repair utility or a promise of arbitrary corrupt-database recovery.

## Evidence and validation
41 new methods cover initialized session cleanup after resolution/terminal/account/interrupt failure,
unavailable account/terminal and stale initialization flags, shutdown failure/retained obligation,
no-session/idempotent disconnect, original error preservation, refused reinitialize and health failure;
configuration/bar/timeframe/closed-only/tick-range validation before SDK calls, exact candle positions
and UTC-offset range conversion; real malformed SQLite/closed connection, interrupted version read
and primary error preservation; production scanner class construction failures, early absent resources,
portfolio validation, cleanup/GUI failure and retry, main/background signal ownership, partial handler
installation, host replacements, repeated/concurrent/preclosed start rejection and lifecycle cleanup.

Feed SDK behavior is mocked. Production scanner class methods are AST-loaded with controlled resources
and a stateful signal fixture, not a real Tk/Windows/MT5 launch. SQLite malformed-file closure is real.
Existing POSIX fork, process/worker/request ownership, full-cycle scanner, broker-data and Node/Flask
regressions remain. A prior cleanup fixture was extended only with new lifecycle admission/handler
seams, preserving its failure-finally assertion. Source/release tests and hashes are in validation docs.
No added application dependency, strategy or automatic order execution. Historical records and account,
audit, risk and profile bindings are not reset. Install only after coordinated backup and stopped writers.

## Remaining enhancement gates
- Intended Windows/Python 3.12/Tk/MetaTrader5 broker startup, partial initialization, native shutdown
  errors/interruptions, reconnect, stale tick/frame, spread spikes and demo shadow/fill comparison.
- SDK session isolation still absent. One feed owner per process; no restoring live history backtests
  through independent MT5Feed objects. Use saved-history research reports and existing historical UI.
- GUI native thread teardown, notifications and OS signal/console behavior remain platform tests;
  invalidating cached decisions is not destruction/join of a real Tk window or notification worker.
- Cleanup failure reports are not successful hardware closure. A stopped instance is single-use;
  uncertain cleanup needs explicit retry/host handling or process termination and coordinated recovery.
- Constructor rollback closes resources, not earlier committed file/audit/history side effects. There
  is no whole-system distributed transaction or forced-crash recovery proof from these fixtures.
- Direct embedding must own runtime leases and use cooperative lifecycle APIs. The single-use gate
  is not cross-process or cross-instance SDK isolation. External host handler changes are respected.
- Long broker/concurrent-reader soak, realistic data volumes and forced-kill/SQLite WAL recovery remain
  necessary. No bug-free, profitability, calibrated probability, security or production-ready claim.
Keep enhancements paused until these operational checks pass on the intended broker installation.
