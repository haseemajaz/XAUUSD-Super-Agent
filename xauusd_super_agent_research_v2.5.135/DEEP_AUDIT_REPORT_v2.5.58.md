# Deep audit — v2.5.58

## Outcome
Reproduced and corrected evaluation-clock and deduplication defects before further enhancements. This is a maintenance release, not certification that the software is bug-free or profitable.

## Evidence and fixes
| Area | Reproduced defect | Correction |
| --- | --- | --- |
| Evaluation snapshots | A filter call could sample different host instants for status and deduplication | Capture one UTC instant before processing and reuse it |
| Clock contracts | Naive instants were implicitly treated as UTC; high-precision timestamps could be truncated or alter boundaries | Strict aware UTC conversion at supported microsecond precision |
| Bucket arithmetic | Float timestamps mishandled pre-epoch/far-future boundaries | Integer microsecond floor division |
| Retention | Fixed two-hour cleanup removed valid long-window claims | Retain until each actual bucket end |
| Concurrent emissions | Separate lookup and registration allowed two calls to emit one slot | Locked, per-instance atomic claim |
| Configuration | Invalid grades, confidence, limits/windows or truthy nonboolean flags bypassed intended contracts | Validate before processing/state effects |
| Portfolio clock | Nanosecond evaluation could exclude an exact-midnight weekly row | Normalize/reject unsupported clock precision before SQL |
| Radar context | Default context used the historical candle opening time; invalid explicit clocks could hide behind empty data | Use nominal completion fallback and validate explicit context once |

## Test design
Added 51 focused methods covering naive/invalid/ISO/offset/NaT clocks, precision loss, exact bucket boundaries, pre-epoch and year-9999 instants, long-window retention, expiry cleanup, invalid-state isolation, captured-once clocks, explicit historical clocks, configuration, fixed/DST session-policy preservation, concurrent same-slot emissions, dedup-disabled behavior, portfolio boundary validation and radar clock routing.

The race regression uses two threads with a barrier on the old lookup path and mocked bias/recalibration work. It proves the reproduced same-slot race, not sustained broker concurrency or native GUI reliability. The baseline v2.5.57 focused run returned 38 failures, 3 errors and 10 passes. The patched full source suite returned 1,862 passes, with no skips. Existing assertions remain intact; the radar sample fixture's formerly naive index is now explicitly UTC.

## Preserved policies
Live London/New York killzones remain local 08–10 with DST handling; live session labels and rollover retain their existing local definitions. Portfolio grouping retains fixed UTC ASIA 00–07, LONDON 07–12, NEW_YORK 12–21 and OFFHOURS otherwise. Legacy research session definitions remain fixed UTC. Harmonizing these requires an explicit intended production policy; this audit deliberately does not choose one.

Radar's fallback is source open plus nominal timeframe. It does not attest broker candle finality, polling time, holidays, full OHLC/cadence validity or closure against an explicit cutoff. Supplied `as_of` takes precedence. Upstream data validation remains necessary.

## Boundaries of guarantees
- Dedup locking applies to one instance and one key. It is not durable/cross-process dedup, an exposure reservation, a whole-batch rollback or latency guarantee. Clock rollback conservatively retains future claims; historical callers should manage ordering or explicitly disable dedup.
- Configuration validation is not immutable configuration or a universal arbitrary-type validator. The shared finite converter continues accepting numeric text. Whole-filter OHLC and metadata authentication is outside this pass.
- Portfolio advisory evaluation can wait after clock capture; admission transactions and financial limits were not redesigned. Legacy stored-timestamp compatibility remains explicit and unchanged.
- No schema migration, historical repair, strategy expansion or automatic order execution was added. The shared live-MT5 backtest API remains disabled. Web/paper/tracker schemas remain 4/3/3; OHLC manifest and Monte Carlo schemas remain 1.

## Release checks
164 Python files parsed/compiled; 2 standalone and 5 extracted inline JavaScript bundles checked. Static non-test AST inspection found zero direct `order_send` call sites; this is not proof against every possible dynamic execution path. Clean release contains 398 manifest-listed payload files; ZIP CRC, exact membership and payload SHA-256 checks passed during packaging. Full clean-stage and extracted-archive suites each passed all 1,862 tests, with no skips.

## Remaining pre-enhancement gates
1. Agree a canonical production session/calendar policy rather than silently merging conflicting definitions.
2. Native Windows/Tk/MT5 testing on the intended broker, including DST, rollover, stale quotes, reconnects and closed-candle behavior.
3. Frozen-signal comparisons across OHLC replay, bid/ask ticks and demo fills; verify costs, structural levels and executable entries.
4. Sustained scanner/checker contention, process shutdown, recovery and cross-process writer tests.
5. Strict-JSON and missing/stale calendar policy checks under real feed conditions.

All validation here is Linux source/synthetic/mocked testing. No native Windows, GUI, broker feed or demo execution was exercised. Back up existing data and extract into a fresh folder; do not run old and new scanners against the same state directory concurrently.
