# v2.5.38 — Serialized runtime shutdown and retained lease ownership

Maintenance only. No strategy, application dependency or automatic execution added.

- Concurrent RuntimeWorkers.shutdown calls now serialize cancellation, drain and lease release. One caller cannot release ownership while another cancellation callback is still running.
- Reentrant shutdown from the cancellation callback returns False instead of invoking cancellation recursively or releasing ownership from inside the outer callback.
- Registered workers do not wait behind an active shutdown coordinator that may be joining them. They return False; the external coordinator remains responsible for draining them before release.
- Wait budgets include shutdown-guard contention. An exhausted contention budget retains the lease. Shutdown remains idempotent after successful release; callback/drain/close failure paths free the coordinator guard for an explicit retry.
- Shutdown timeout is validated against threading.TIMEOUT_MAX before closing state or invoking cancellation. Extremely large finite floats/integers now raise a controlled ValueError instead of causing late native wait/conversion overflow.
- Noncallable worker targets and empty/nonstring names fail before thread creation or registration. This does not catch arbitrary exceptions raised by otherwise valid worker functions.

## Compatibility and operating limits

False means shutdown did not complete: retain ownership and retry after workers/callbacks/requests finish. Never manually close/delete the runtime lock to bypass it. Cancellation callbacks must remain bounded/cooperative and idempotent across explicit retries. The timeout bounds coordination/drain waits, not arbitrary Python callback execution or filesystem close duration; no thread is forcibly killed.

Request draining still relies on balanced enter_request/leave_request calls; unregistered threads/child processes are not covered. Runtime instances remain single-use, and reuse after fork remains rejected. Process exit/forced kill is not equivalent to durable state recovery. Real Windows/MT5 startup/reconnect/shutdown, operational soak and forced-kill/WAL/backup recovery remain enhancement gates.

Schemas stay web/paper/tracker 4/3/3 and OHLC manifest 1. Stop launchers and back up/preserve full coordinated histories/audit/risk/ownership state before upgrade. Live shared-MT5 SDK backtesting remains disabled.
