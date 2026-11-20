# Deep Analysis Report — v2.3.0

## Executive assessment

The v2.2 build had strong closed-candle, abstention-first research controls,
but the deeper audit found four material lifecycle and evidence-governance
gaps: long work could not be cancelled, database backups could grow without
bound, several live packet writers still used collision-prone fixed temporary
filenames, and forward-demo reporting could silently accept duplicate or
malformed outcome rows without uncertainty or preregistered gates.

Version 2.3.0 corrects those gaps without adding order execution.

## Improvements completed

### 1. Controlled lifecycle

- Backtests now poll a cooperative cancellation predicate between scan steps.
- The web API exposes a local protected cancellation route and the Backtest
  page exposes an operator Cancel control.
- Scanner reconnect waits and hourly exports use interruptible event waits.
- Shutdown requests also cancel active backtests.

### 2. Persistence and schema safety

- SQLite records schema version 1 and refuses to open a newer schema that the
  running build cannot safely interpret.
- Backup filenames include microseconds and automatic retention is bounded to
  10 by default (configurable from 1 to 100).
- AI exports, candle matrices, radar, SMC, Fib/FVG, MA/RSI, gold intelligence,
  FVG research/tracking, and risk state all use the same unique-temp durable
  atomic writer.
- POSIX directory entries are synchronized where the filesystem supports it.
- Recoverable packet-write failures are visible through rate-limited warnings.

### 3. Reproducible evidence

- Saved research artifacts now include build version, UTC generation time,
  complete non-secret configuration, runtime identity, and a stable SHA-256
  configuration fingerprint.
- Audit events use the current build as their default rule version and are
  flushed and synchronized before return.
- The web backtest no longer reconnects to MT5 merely to classify already
  loaded frames.

### 4. Prospective validation

- Demo outcomes are matched only to known event hashes.
- Duplicate hashes, malformed audit lines, unknown events, and non-finite PnL
  are reported as data-integrity failures.
- Reports include completed-outcome coverage, Wilson 95% win-rate intervals,
  deterministic bootstrap 95% expectancy intervals, profit factor, max
  drawdown, and side/regime/session breakdowns.
- Preregistered gates require sufficient outcomes, positive expectancy, a
  positive lower expectancy bound, acceptable drawdown, bounded regime profit
  concentration, one frozen rule version, and clean data.

## Validation evidence

- 115/115 unit and regression tests passed.
- Python compilation and AST parsing passed.
- Embedded JavaScript syntax passed for all five HTML applications.
- No runtime CDN dependency or automatic order-execution path was introduced.

## Remaining priorities

### High priority

1. Run the unchanged v2.3.0 rules for 4–8 weeks on the intended broker demo
   feed using acceptance criteria frozen before observation.
2. Validate Windows + MetaTrader 5 reconnect, shutdown, cancellation, symbol
   mapping, DST/session behavior, and broker contract specifications on the
   target machine.
3. Independently review whether every historical feature is point-in-time
   equivalent under the exact live feed and candle-close semantics.

### Medium priority

4. Split `patterns.py` and `server.py` behind characterization tests.
5. Add migration functions when schema version 2 is actually required; v2.3
   provides version detection and compatibility refusal, not a hypothetical
   migration.
6. Add browser automation for keyboard, narrow-screen, cancellation, and
   chart-fallback behavior.
7. Produce a cryptographically signed release manifest and platform-specific,
   hash-locked dependency sets from clean Windows builds.

## Research conclusion

The system is more reproducible and operationally controllable, and its demo
evidence gate is materially harder to fool accidentally. None of these
engineering results proves profitability. Keep the system in research/shadow
mode until prospective, cost-inclusive, broker-specific evidence passes the
frozen gates and receives independent review.