# v2.5.28 — Runtime lifecycle maintenance

- Move web database initialization, research binding/recovery and exporter startup behind acquired runtime ownership; imports no longer perform those operations.
- Serialize explicit runtime startup and reject duplicate initialization or an unavailable database module.
- Register one draining shutdown owner rather than releasing the directory lease before cancellation.
- Track workers and in-flight Flask requests; block new work during drain and retain ownership after timeout or cancellation failure.
- Detach inherited lease descriptors after POSIX fork without unlocking the parent; reject inherited worker ownership and serialize lease operations.
- Ensure web MT5 cleanup runs for connection-phase cancellation/errors as well as loop exit.
- Replace console-scanner reentrant signal cleanup with flag-only cancellation and bounded idle polling; always attempt both feed and ledger cleanup.
- Disable live-server MT5 backtest initiation (HTTP 409), its button and misleading reconnect guidance. Existing saved results remain readable; CSV offline research is separate.
- Add 32 runtime/Flask/fork/cleanup regressions. Existing entrypoint/cleanup fixtures follow the new supervised/finally seams without dropping their ownership/error-reporting assertions.
- Advance build identity to 2.5.28. Web/paper/tracker schemas remain 4/3/3; no strategy or automatic order execution added.
