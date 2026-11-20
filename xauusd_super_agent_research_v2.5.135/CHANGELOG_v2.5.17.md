# v2.5.17 — Focused Windows startup/runtime hotfix

Baseline: v2.5.16. Trigger: reported Windows launch logs, not strategy enhancement.

- Create the missing guidance-panel separator before packing it (GUI NameError).
- Iterate tracker_snapshot.latest_events.events, not the envelope's string keys,
  when writing paper audit events. Preserve dictionary-only audit validation.
- Publish web fib_fvg_events as a list rather than an envelope object.
- Skip WATCH/non-directional context before directional candle gating in the web
  and paper alert paths. Retain strict rejection of unknown candle-gate sides.
- Use build_info.VERSION in desktop/web startup banners instead of stale v0.6.3.
- Retry atomic replacement only for Windows errors 5/32/33, six attempts total,
  with delays totaling 1.55 seconds. Persistent denial still raises, cleans its
  temporary file, and preserves the prior destination; no delete-then-rename.
- Add nonblocking OS runtime lease to both standard live entrypoints sharing the
  installation's output directory. A second live launcher exits with instructions.
  Existing lock files are retained; OS ownership is released on crash/exit.
- Include exception tracebacks and remove reconnect-on-arbitrary-error behavior.
  MT5Feed's existing terminal-loss reconnection remains in its read methods.
- Add 19 regression tests, including real GUI construction with mocked Tk widgets,
  actual event-consumer code with real tracker/audit, mixed WATCH/BUY/SELL loop,
  complete scanner/web control-flow cycles with fake feed/analysis, transient and
  persistent replacement failures, Linux process exit, and mocked Windows locks.

Ledger schema stays 3. No downgrade, state reset, strategy changes, or automated
order execution. 397/397 tests pass locally. Windows/MT5/Tk was not available in
this environment; Windows lock/replace behavior was fault-injected, not certified.
