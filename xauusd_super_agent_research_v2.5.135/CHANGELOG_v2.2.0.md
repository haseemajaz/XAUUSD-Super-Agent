# Changelog v2.2.0 — Integrity, Reproducibility, and Offline Hardening

## Research correctness

- Corrected outcome analytics so expired observations are treated as censored instead of losses.
- Added a 95% Wilson confidence interval around observed win rate.
- Added a 30-completed-trade sample gate labelled `PRELIMINARY` below threshold and `OBSERVATIONAL` above it.
- Made Monte Carlo output deterministic by default (`seed=42`), exposed the seed in results, and validated simulation inputs.
- Corrected UTC handling when matching stored setup timestamps to MT5 bar indexes.

## Persistence and recovery

- Upgraded atomic JSON writes to unique same-directory temporary files with flush + `fsync` before atomic replacement.
- Enabled SQLite WAL mode, a 10-second busy timeout, foreign keys, and normal synchronous durability.
- Database clearing now creates a consistent timestamped backup first.
- Database clearing now clears setups, all signals, and ticks in one transaction rather than leaving signal history behind.
- JSON database exports and backtest results now use the shared atomic writer.

## Web and UI safety

- Added a 64 KiB request-body ceiling and JSON 413 response.
- Added a restrictive Content Security Policy while preserving the local inline application.
- Vendored Chart.js 4.4.1 locally, removing runtime CDN and Google Fonts dependencies.
- Escaped feed-, file-, and user-derived strings in dashboard, backtest, and Studio renderers.
- Hardened inline dashboard event payloads against quote and tag injection.
- Backtest failures are logged server-side without exposing Python tracebacks through the API.
- Backtest MT5 connections are closed on failure paths.

## Verification

- Added five v2.2 regression tests.
- Full suite: 106/106 tests passed.
- Python compilation, five embedded JavaScript syntax checks, Flask route smoke tests, local asset serving, and oversize-request rejection passed.

Automatic execution remains disabled. This is research and paper-trading software, not financial advice.
