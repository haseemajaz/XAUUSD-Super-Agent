# Windows + MT5 smoke checklist — the one remaining manual gate

Everything else in v2.5.137 is verified by the automated suites (Python
unittest, Node headless, ruff, release manifests). The checks below need a
real Windows machine with MetaTrader 5 and cannot be automated from the
build sandbox. Run them once per release, on a **DEMO** account, and record
the result at the bottom of this file.

Release: v2.5.137 · Machine: __________ · MT5 build: ______ · Date: ______

## Setup
- [ ] Fresh extraction of the release zip into a clean folder (no old data).
- [ ] `SETUP_WINDOWS.bat` completes; the pip-audit step reports no known
      vulnerabilities (warnings reviewed if any).
- [ ] `python -m unittest discover -s tests` passes on Windows too.

## MT5 connection (DEMO account only)
- [ ] MT5 terminal open, logged into a DEMO account, XAUUSD (or the broker's
      suffixed symbol, e.g. XAUUSDm) visible in Market Watch.
- [ ] Start the server (`START_SERVER.bat` or `python server.py`); the
      banner shows the expected version and http://localhost:5000.
- [ ] Dashboard loads; the scanner connects to MT5 within ~30 s and the
      "MT5 not connected" banner clears.
- [ ] Live quote updates on the dashboard; chart candles advance.

## Research behaviour
- [ ] After warm-up (>= 250 bars per timeframe), signals publish to the
      dashboard and the terminal page; the opportunity radar populates.
- [ ] The header still reads **Research only · Execution disabled** and
      `/api/health` (or status payload) reports `execution_enabled: false`.
- [ ] No order of any kind is placed (check the MT5 Trade/History tabs —
      they must show no activity from this app).
- [ ] Backtest page loads and a short backtest run completes and renders.
- [ ] Standalone scanner (`python scanner.py`) connects, scans and shows
      the console/GUI dashboard without errors.
- [ ] Browser edition: `python serve_browser.py --port 8766 --no-browser`
      serves the page; the chart renders from the live XAUS feed (or the
      stale/unavailable state shows correctly with the network blocked).

## Shutdown
- [ ] Ctrl+C stops the server cleanly; no orphan python processes remain.
- [ ] Restarting reuses the same data directory without errors.

Result: PASS / FAIL (circle one) · Notes: ________________________________

---

# Scenario-based shadow acceptance (merged from the analytics-integrity line)

## Before testing

- [ ] Stop all project launchers and back up the entire existing installation, including its data, ledger, risk state, settings and audit files together. Work from a fresh extracted folder; do not overwrite a running installation. Do not share its data folder with another scanner.
- [ ] Record the package checksum, Windows and Python versions, MT5 build, broker/server, symbol as actually resolved, timezone, test dates and test operator. Redact account identifiers and credentials from shared evidence.
- [ ] Use a broker demo or other explicitly approved research account. Open and sign in to MT5 privately; make the broker's gold symbol visible in Market Watch. Set and check the system clock.
- [ ] Install the documented dependencies, then start **one** launcher only. `START.bat` runs the web dashboard; `START_SCANNER.bat` runs the separate standalone scanner. Their behavior is not interchangeable.
- [ ] Confirm the interface says research only and execution disabled. No order should be submitted during the test; independently inspect the MT5 order/deal history if appropriate.

## Web dashboard acceptance (`START.bat`)

For each case, record time, steps, expected result, observed result, pass/fail, screenshots or redacted logs, and recovery behavior. Never paste credentials into the report.

- [ ] **Startup / no connection:** before a valid scan, prices, observations and publication times should not appear as current; connection help should be accessible. An unavailable feed is not a confirmed empty signal result.
- [ ] **Healthy feed:** after a completed cycle, compare the displayed symbol, quote and UTC observation/scan times with MT5 and the machine clock. Account for normal movement, spread, display rounding and separate observation times; document discrepancies, not merely a screenshot.
- [ ] **Candles:** compare several closed candles and timeframes with MT5, including a session boundary. Document source timezone, broker session/calendar assumptions, gaps and any differences. Tick volume is not exchange volume.
- [ ] **Stale/disconnected:** disconnect the terminal or network in a controlled test. Check that current prices, timestamps and dependent views become unavailable within the app's freshness rules. Restore connectivity and check that a new completed publication is needed for recovery.
- [ ] **Calendar disclosure:** confirm the web overview continues to state that its scanner does not apply the standalone scanner's news gate, even when a calendar file is present. Check news independently. Do not interpret this notice as a working calendar integration.
- [ ] **Identity / restart:** safely stop and restart the app and MT5; verify reinitialization, data isolation and documented behavior. If changing account or symbol, use a separate backed-up research profile and confirm the app refuses unsafe identity changes rather than mixing histories.
- [ ] **Charts and views:** compare Overview, Chart Studio and Radar during normal, unavailable and recovered states. Check timestamps, selected observations, chart synchronization, replay labels and exports. Do not assume a blank view means no signal.
- [ ] **Notifications and accessibility:** explicitly grant notification permission only if desired, then check actual delivery, duplicate behavior, keyboard navigation, light/dark and target display sizes. Alerts are not guaranteed and require the app/browser to be active as documented.
- [ ] **Long run:** agree a soak duration and sampling schedule before testing; record CPU, memory, data/log growth, disconnections, recovery and missed updates. Test stop/restart and a backup restore on a separate copy. Do not declare continuous availability based on a short run.

## Separate standalone scanner calendar check (`START_SCANNER.bat`)

- [ ] Review the standalone scanner's calendar configuration and `news_gate.py`; the defaults do **not** require coverage and do **not** fail closed on an unavailable source. These settings do not change the web dashboard scanner.
- [ ] For a controlled, strict test, use a valid, current calendar and matching coverage metadata, then run the standalone scanner with `--news-fail-closed --news-require-coverage`. See the calendar and command-line guidance in the desktop README. Example files are examples, not live news coverage.
- [ ] Test available, missing, stale, incomplete and malformed inputs with isolated test files, and record whether observations are blocked and why. Restore the actual intended configuration afterward. Strict mode can reduce available observations; source validity still cannot prove that all relevant events are present.

## Result record

| Scenario | Environment / time (UTC) | Expected | Observed | Pass / fail / not tested | Evidence / follow-up |
|---|---|---|---|---|---|
| | | | | | |

**Release decision:** list unresolved issues and their owners. Do not treat synthetic tests, a successful connection, or this checklist as authorization for live trading.
