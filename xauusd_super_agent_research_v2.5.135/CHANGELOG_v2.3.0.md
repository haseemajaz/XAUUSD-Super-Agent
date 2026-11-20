# Changelog — v2.3.0

## Research integrity

- Added deterministic build and configuration fingerprints to backtest,
  AI-export, and forward-demo artifacts.
- Rebuilt forward-demo reporting around preregistered gates, Wilson win-rate
  intervals, deterministic bootstrap expectancy intervals, max drawdown,
  grouped regime/session/side evidence, and profit-concentration checks.
- Added strict validation for malformed audit lines, duplicate/unknown event
  hashes, non-finite outcomes, and mixed rule versions.
- Updated the default audit rule version to `super-agent-2.3.0`.

## Reliability and persistence

- Added cooperative backtest cancellation with a Backtest-page control and
  `/api/backtest/cancel`.
- Scanner reconnect delays, periodic exports, and backtests now respond to
  shared shutdown/cancellation events.
- Added SQLite `user_version` checks and rejection of newer incompatible
  schemas.
- Added microsecond-unique database backup names and bounded retention
  (`XAUUSD_BACKUP_RETENTION`, default 10).
- Consolidated live research packet and risk-state persistence on the shared
  unique-temp, fsync, atomic-replace helper.
- Added POSIX directory fsync where supported.
- Added rate-limited warnings for recoverable packet-persistence failures.
- Removed an unnecessary second MT5 connection from web backtest regime
  analysis.

## Interface and observability

- Added a Cancel button and explicit `cancelling`/`cancelled` states.
- Expanded `/api/system/status` with lifecycle, database schema, and backup
  retention information.

## Validation

- Expanded the test suite from 106 to 115 tests.
- Added regression tests for cancellation, fingerprints, schema compatibility,
  backup retention, rate-limited logging, durable audit versioning, and
  forward-demo acceptance gates.

The project remains research/shadow software. No automatic order-execution
path was added.