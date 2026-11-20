# XAUUSD Super Agent v2.1.0 — Deep Analysis Report

## Executive verdict

The project is a mature research and paper-observation platform with unusually
broad deterministic coverage: eight timeframes, closed-candle controls,
point-in-time research, explicit signal lifecycle rules, risk gates, a
persistent ledger, an opportunity radar, and a capable charting workspace.
Its strongest quality is not the number of indicators; it is the effort to
separate evidence, readiness, risk, and execution.

The largest remaining uncertainty is statistical, not visual or technical.
No source-code review can establish a live trading edge. Promotion should
still require broker-specific, unchanged demo-forward observation and an
untouched holdout evaluation.

## What was analyzed

- 49 top-level Python modules and 30 test modules
- 3,751 lines of HTML across the dashboard, backtester, radar, Studio, and docs
- setup and repair launchers
- SQLite persistence, JSON packet persistence, exports, and runtime paths
- every current automated test
- the v0.2–v2.0.1 release history and the existing v1.0/v1.1 handbooks

## Strongest areas

1. **Research integrity.** The event backtester enters on the next bar,
   handles same-bar ambiguity conservatively, and models costs.
2. **Closed-candle discipline.** Higher-timeframe data is hidden until its
   close and signal gates use completed candles.
3. **Transparent opportunity workflow.** Watching, armed, triggered, retest,
   invalidation, expiry, readiness blockers, and grades are separated.
4. **Risk separation.** Broker-aware sizing, geometry checks, spread limits,
   daily anchors, portfolio limits, and drift quarantine are not delegated to
   an LLM.
5. **Gold-native context.** Optional DXY, yields, futures, COT, and options
   context is time-bounded and does not override the broker feed.
6. **Operator visibility.** Dashboard, radar, Studio, exports, health status,
   and ledger tools expose why a candidate exists or is blocked.

## Material weaknesses found

### 1. Working-directory coupling

Several server pages and research packets were addressed with relative paths.
A Windows shortcut often masks this, but an IDE, scheduled task, or service
can launch from another directory and silently read or write the wrong place.

**v2.1 action:** server assets and scanner persistence now resolve against the
installed project directory.

### 2. Wildcard browser access

The server emitted `Access-Control-Allow-Origin: *` even though normal use is
same-origin. CORS does not itself authorize writes, but a permissive policy
needlessly enlarges the browser-facing surface.

**v2.1 action:** CORS is disabled by default and accepts only an explicit
allow-list.

### 3. Unprotected local write routes

Database export/clear, backtest start, and AI export are mutating operations.
A malicious webpage should not be able to drive them through a user's local
browser, and LAN exposure should not permit unauthenticated writes.

**v2.1 action:** exact-origin checks protect browser writes; non-loopback
writes require a constant-time token match.

### 4. Destructive action was single-step

The dashboard asked for browser confirmation, but the API itself did not
require confirmation.

**v2.1 action:** `/api/db/clear` now requires `{"confirm":"CLEAR"}`.

### 5. Unbounded history query

The signal-history endpoint accepted arbitrary limits and unsupported
timeframes.

**v2.1 action:** results are capped at 1,000 and timeframe values are
allow-listed.

### 6. Browser note rendering

Studio alert notes were interpolated into HTML. The values are local, but
rendering user-entered text as markup is unnecessary.

**v2.1 action:** toast content now uses text nodes.

## Architecture risks still open

1. `patterns.py` remains a 3,000-line detector monolith. Split by evidence
   family only with characterization tests to avoid changing semantics.
2. `server.py` combines HTTP routes, scanner orchestration, database
   maintenance, and backtest jobs. Extract services incrementally.
3. Several optional failures are intentionally swallowed. Replace silent
   catches with structured, rate-limited diagnostics where operator action is
   possible.
4. The backtest page depends on a public Chart.js CDN. Vendor a pinned local
   build for fully offline deployments.
5. The development Flask server is appropriate for localhost research, not
   public hosting. Do not expose it directly to the internet.
6. External macro context remains manually supplied and must be timestamped
   correctly; stale or future rows should continue to be rejected.

## Statistical and trading limitations

- A high confluence score is a ranking, not a probability.
- Tick volume is broker-specific activity, not centralized exchange volume.
- Historical performance is sensitive to spread, slippage, session, symbol
  suffix, data gaps, and broker execution.
- FVG, SMC, Fibonacci, candle, RSI, and moving-average features are correlated;
  counting them independently can exaggerate confidence.
- Gold behavior changes around macro releases, holidays, rollovers, and regime
  shifts.
- The system does not place orders and should remain that way until the
  validation gates below are met.

## Recommended promotion gates

1. Freeze code and configuration for 4–8 weeks of demo-forward observation.
2. Use the exact target broker, account type, symbol, and spread conditions.
3. Predefine outcome rules and do not relabel losing observations.
4. Report expectancy, profit factor, maximum drawdown, Brier score, calibration
   error, and sample size by strategy, side, session, timeframe, regime, and
   month.
5. Keep a final untouched holdout period.
6. Require positive net expectancy after realistic costs and acceptable
   drawdown stability across folds—not only in aggregate.
7. Re-run the full suite and archive data hashes before any promotion.

## Recommended next engineering sequence

### Phase A — maintainability

- characterize and split `patterns.py`
- extract scanner orchestration from `server.py`
- introduce structured JSON logging with error codes and rate limits
- add a configuration schema and startup diagnostics

### Phase B — research rigor

- add purged or embargoed walk-forward folds for overlapping horizons
- publish reliability diagrams and expected-calibration error
- add parameter-sensitivity surfaces and strategy-ablation reports
- measure stability by broker and spread regime

### Phase C — operator resilience

- vendor Chart.js locally
- add ledger backup/restore and retention settings
- add controlled shutdown and job cancellation
- add a health page for disk, database, packet age, and last successful cycle

## Validation result

- Python compilation: passed
- Automated tests: 101 passed
- Existing research behavior: preserved
- Automatic execution: absent