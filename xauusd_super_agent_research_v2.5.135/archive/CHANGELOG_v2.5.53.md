# Changelog — v2.5.53

Maintenance-only standalone backtest lifecycle and complete-window replay.

- Standalone runner validates configuration before allocating an MT5 feed: nonempty unique supported timeframe list/tuple, genuine integer history of at least 180 bars, finite confidence 0–100, positive balance and finite risk percentage in (0,100]. Boolean inputs cannot masquerade as numeric configuration.
- Timeframe lists are detached from caller mutation, so replay inputs remain aligned with captured provenance. None retains the original M5/M15/H1 defaults; an explicitly empty list is no longer silently replaced by defaults.
- Cooperative cancellation is checked before feed allocation, after connect/load/regime/final scan, after feed cleanup, after analysis and immediately before result publication. Last-stage cancellation cannot silently publish a completed result when already observed.
- Cancellation callbacks must be callable or None and return an actual boolean decision (including numpy bool), not truthy text or arbitrary objects.
- Owned cleanup covers unsuccessful/exceptional connect as well as scanning. Primary errors and interrupts remain primary if disconnect also fails; secondary cleanup failures become diagnostic notes. Cleanup-only failure prohibits analysis/publication.
- Detector-raised BacktestCancelled propagates instead of becoming a skipped-scan warning. Ordinary detector error handling is unchanged.
- Backtester constructor validates positive integer lookback/horizon. Pre-cancel is honored even for too-short histories, and prior-instance results are reset before validation/cancellation.
- Replay includes the final scan origin with a fully available forward horizon. Expired exit_bar now identifies the actual close-mark bar, not the exclusive end index outside the dataset.
- Added 42 regression methods using a synthetic feed and synthetic candles, including preserved artifacts, final checkpoint semantics, publication errors, cleanup exception identity and exact replay boundaries.

Schemas unchanged: web/paper/tracker 4/3/3; OHLC manifest 1. No strategy thresholds, dependencies or automatic order execution added. The shared live-server MT5 backtest route remains disabled with HTTP 409.

Compatibility: invalid/empty/duplicate configuration and nonboolean cancellation adapters now raise ValueError before SDK activity. Valid missing-SDK runs still return unavailable. Replay counts may change because a previously omitted final complete window is now included; rerun frozen datasets rather than comparing unchanged hashes as equivalent methodology. Cancellation cannot preempt an uncooperative SDK/analysis callback or a write already past the final checkpoint; late requests do not roll back published files. Cleanup failure is not proof of native terminal shutdown and requires controlled recovery before retry. No historical artifacts are repaired, and publication preserves existing atomic-write behavior. Windows/Tk/MT5, broker shadow, sustained contention and coordinated recovery remain gates.
