# Deep Analysis Report — v2.2.0

## Executive assessment

The strongest property of the system remains its deterministic, abstention-first research architecture: closed-candle inputs, explicit blockers, conservative same-bar handling, independent evidence groups, and no execution path. Version 2.2.0 improves correctness and operability without changing that boundary.

The most important newly identified defect was statistical rather than cosmetic: expired observations were included in the win-rate denominator and implicitly behaved like losses in expectancy weighting. They are now treated as censored observations and reported separately. This materially improves the meaning of the dashboard statistics, but does not establish an edge.

## Improvements completed

### 1. Statistical integrity

- Win rate, expectancy, drawdown, grade, timeframe, and strategy summaries now use completed wins/losses only.
- Expired observations remain visible as censored records.
- Analytics now include a Wilson 95% confidence interval and a minimum-sample gate.
- Monte Carlo simulations are reproducible by seed and reject invalid parameters.
- Stored UTC setup times align correctly with naive or timezone-aware MT5 indexes.

### 2. Persistence and database integrity

- Concurrent JSON writers no longer share a fixed `.tmp` filename.
- Atomic writes flush and synchronize content before replacement.
- SQLite uses WAL, busy timeout, foreign keys, and transactional clearing.
- A consistent timestamped database backup is created before clearing.
- Clear now covers all generated observation tables, fixing the prior partial-clear behavior.

### 3. Browser and API attack surface

- Request bodies are capped at 64 KiB.
- Responses include a Content Security Policy in addition to the existing no-sniff, framing, referrer, permissions, and no-cache controls.
- Chart.js is bundled locally; runtime CDN and remote-font dependencies were removed.
- Dynamic UI strings and inline event payloads are escaped.
- Server tracebacks stay in server logs instead of API-visible state.

### 4. Operational reliability

- Backtest result persistence is atomic.
- Backtest MT5 sessions close on exception paths.
- Route smoke tests verify the dashboards, local vendor asset, system-status API, CSP, and 413 response.

## Validation evidence

- 106/106 unit and regression tests passed.
- All Python files compiled successfully.
- Five embedded JavaScript programs passed syntax validation.
- Flask smoke checks returned HTTP 200 for `/`, `/backtest`, `/static/vendor/chart.umd.js`, and `/api/system/status`.
- A 70,000-byte JSON request was rejected with HTTP 413.
- Chart.js 4.4.1 is vendored at `static/vendor/chart.umd.js`; SHA-256: `74401d738dd3e03ee5dfb3b6841210fe2c4ead8a960c4011ca4ba0b78a9fd8f3`.

## Remaining priorities

### High priority

1. **Prove or reject the edge.** Run unchanged, broker-specific demo-forward collection for at least 4–8 weeks. Pre-register acceptance thresholds and report confidence intervals, costs, abstention rate, and regime breakdowns.
2. **Prevent selection bias.** Freeze strategy parameters before forward observation. Keep exploratory and confirmatory datasets separate.
3. **Add controlled cancellation and shutdown.** Long backtests and MT5 reconnect loops are still daemon-thread based and not cooperatively cancellable.
4. **Expand integration tests on Windows with MT5.** The current environment validates pure logic and HTTP behavior but cannot prove broker-terminal behavior.

### Medium priority

5. Split the 3,000-line `patterns.py` by indicator, structure, candle, session, and strategy domains while preserving outputs through characterization tests.
6. Split the 1,200-line `server.py` into application factory, routes, scanner service, and backtest service.
7. Replace remaining broad exception suppression with structured, rate-limited logs and explicit degraded-state telemetry.
8. Add schema-versioned migrations and automatic backup retention limits for long-running installations.
9. Add property-based tests for price geometry, NaN/inf handling, malformed feed rows, and timestamp boundaries.

### Lower priority

10. Add accessibility and browser automation checks for keyboard operation, focus order, narrow displays, and chart fallbacks.
11. Add signed release manifests and dependency hash locking for repeatable deployments.
12. Add export metadata containing build version, broker, symbol mapping, timezone, spread model, and configuration fingerprint.

## Research conclusion

Engineering quality and safety improved, but software correctness is not evidence of profitability. The current labels should remain research-only. Do not enable automatic order execution unless an independently reviewed, prospective, cost-inclusive validation demonstrates stable performance and all operational controls are tested in the exact broker environment.
