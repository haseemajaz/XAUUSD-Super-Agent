# Deep audit — v2.5.53

## Scope and reproductions

Audited backtest job/runner cancellation, feed ownership, replay boundary indices and active API policy. The live-server MT5 runner remains disabled because separate feed objects share the process-global SDK; no dormant server worker was re-enabled. Corrections target the public standalone run_backtest and in-memory Backtester paths. Synthetic mocked feed/analysis and pandas candles only; no real SDK, broker connection or production history was used.

The final 42-method suite against v2.5.52 produced 30 failures, 4 errors and 8 passes without skips. Those outcomes are not independent bug counts. The errors reproduce primary failures masked by disconnect and inappropriate cancellation-callback exceptions; they are not fixture setup failures.

Reproductions included cancellation requested by the last load, last scan, analysis, Monte Carlo or disconnect still reaching publication; failed connect outside cleanup ownership; disconnect errors replacing a scan/cancellation exception; duplicate timeframe replay inflating sample counts; fractional bars differing from truncated provenance; mutable timeframe inputs changing the replay after provenance capture; and exact lookback+horizon datasets performing zero scans despite one complete forward window.

## Corrections

### Preflight and detached settings

Runner preflight normalizes before checking SDK availability or constructing a feed. It accepts None defaults or a detached nonempty unique list/tuple from M1/M5/M15/M30/H1/H4/D1/W1. Bars must be a genuine integer >=180 (150 lookback +30 forward); supported numpy integers normalize to native integers. Confidence, balance and risk are finite, nonboolean values with stated ranges. Existing valid defaults/thresholds remain unchanged. An invalid request cannot run expensive native history collection before failing later at provenance or simulation.

Backtester separately validates positive integer lookback/horizon and confidence. Instance trade results reset before cancellation validation, preserving the old fresh-run state rather than leaving prior results behind when pre-cancel is added.

### Cooperative cancellation and publication

Shared checkpoints require callable-or-None and actual boolean results. They cover SDK allocation boundary, connect, history loading, regime detection, scan completion, cleanup completion, analysis completion and the final pre-publication boundary. Backtester checks pre-cancel even for insufficient data and again before returning the final scan result.

Detector-raised BacktestCancelled is also propagated rather than swallowed as an ordinary skipped-scan warning. If a checkpoint observes cancellation, BacktestCancelled propagates and the prior results artifact is unchanged. The tests verify no downstream analysis/Monte Carlo/publication at relevant checkpoints. A publication exception remains an exception and retains the prior artifact under the mocked failure test plus inherited atomic-write checks.

This is deliberately cooperative: native SDK calls, analysis/Monte Carlo and arbitrary callbacks may take time before the next checkpoint. No thread termination or forced interruption was introduced. The final checkpoint is the cancellation/publication boundary; a request arriving inside the subsequent write does not retract a completed result. A control test verifies returned success and saved artifact remain aligned in that late-request case. This is not a cancellation lock around filesystem commit or a multi-process job coordinator.

### Feed cleanup ownership

The context owns a constructed feed before calling connect. False-connect, connect exception, scan failure or interrupt all receive a final disconnect attempt. With a primary exception, any cleanup BaseException is noted using the existing robust diagnostic helper and the original exception identity is preserved. Without a primary, disconnect failure remains an error and prevents later analysis or publication.

A failed disconnect does not prove terminal cleanup or authorize automatic retry. This pass does not create a process-global MT5 recovery manager; controlled native recovery/restart remains necessary after uncertainty. Constructor failure before a feed exists cannot clean an unreturned native object; the MT5Feed constructor itself remains non-initializing.

### Complete replay windows and expiry indexing

The scan range includes n-forward when it falls on the fixed five-bar cadence. Exactly lookback+forward rows therefore provide one valid origin, with detector input restricted to prior rows and the forward slice fully available. No partial horizon or future detector input is added. The default stride, stop-first policy, confidence threshold and strategy definitions are unchanged.

For expiry, exit_price uses close[end_bar-1]; exit_bar now references that same actual bar rather than exclusive end_bar, which could equal len(df). Holding duration stays the number of evaluated bars. Frozen replay results must be regenerated because correcting omitted final origins can change counts/outcomes; this is a methodology correction, not proof of improved profitability.

## Validation

42 new methods cover cancellation at lifecycle phases, false/exceptional connect, primary/secondary interrupts, cleanup-only/publication failures, unsupported configuration, boolean/nonfinite inputs, detached provenance, native integer compatibility, missing SDK behavior, complete horizon scans, actual expiry indexing, prior-result reset and disabled live-server API policy. All inherited behavioral assertions remain; only current-version strings advance. Source, clean-stage, extracted-archive, Python/JavaScript and exact ZIP checks accompany the release.

## Limits and remaining gates

- Actual native Windows/Python 3.12/Tk/MT5, SDK interruption behavior and broker history/fills were not tested. Mocked cleanup success is not native certification.
- Cancellation does not roll back after the final publication checkpoint. Multiple independent standalone processes targeting the same artifact are not given job IDs or a new publication coordinator here.
- This pass does not replace all legacy backtest statistics/result-reader schema or provenance contracts. Legacy OHLC simulation remains distinct from bid/ask tick and demo fills; use frozen cross-model comparisons before enhancements.
- No historical artifact/ledger is rewritten automatically. Schemas remain web/paper/tracker 4/3/3 and OHLC manifest 1. No strategy threshold, dependency or automatic execution addition; the live-server shared-SDK backtest stays disabled.
- Existing runtime leases, uncertain transaction quarantine, custom-adapter and backup requirements remain. Sustained contention, forced-kill/WAL/coordinated restore and intended-broker demo-shadow runs remain pre-enhancement gates.
