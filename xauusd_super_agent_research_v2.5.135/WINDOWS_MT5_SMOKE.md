# Windows + MT5 smoke checklist — the one remaining manual gate

Everything else is verified by the automated suites (Python
unittest, Node headless, ruff, release manifests). The checks below need a
real Windows machine with MetaTrader 5 and cannot be automated from the
build sandbox. Run them once per release, on a **DEMO** account, and record
the result at the bottom of this file.

Release: v2.5.151 · Machine: __________ · MT5 build: ______ · Date: ______

## Setup
- [ ] Fresh extraction of the release zip into a clean folder (no old data).
- [ ] `SETUP_WINDOWS.bat` completes; the pip-audit step reports no known
      vulnerabilities (warnings reviewed if any).
- [ ] `python -m unittest discover -s tests` passes on Windows too.
- [ ] MetaTrader5 package version check (check added in v2.5.141): record
      `pip show MetaTrader5` and the MT5 terminal build. The pin in
      requirements.txt is 5.0.6231 (bumped in v2.5.151 from 5.0.45
      for installability only: 5.0.45 has no cp312 wheel and setup
      is Python-3.12-only, so it could not install at all). The
      bumped pin is not yet accepted on Windows — this checklist is
      its acceptance gate, unchanged. Confirm the installed version
      is 5.0.6231, note it + the terminal build in the test record,
      and if you bump it again, re-run this whole checklist —
      never bump it from a non-Windows environment without an
      installability justification.

## MT5 connection (DEMO account only)
- [ ] MT5 terminal open, logged into a DEMO account, XAUUSD (or the broker's
      suffixed symbol, e.g. XAUUSDm) visible in Market Watch.
- [ ] Start the server (`START.bat` or `python server.py`); the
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

---

# Coverage-threshold validation against the real feed (v2.5.138, Bundle E)

The quote-coverage thresholds in `quote_coverage.DEFAULT_CONFIG`
(`max_gap_seconds = 300`, `min_samples = 2`) are **provisional** — they
were set without real feed data and must not be treated as validated
until this procedure has been run and its results recorded here. This
is a manual gate: it needs a live MT5 DEMO feed over several sessions.

## What to capture
- [ ] Run the server against the DEMO feed for at least 5 trading days,
      covering: the daily session break, a weekend reopen, and at least
      one low-liquidity window (e.g. the hour before the US close).
- [ ] Keep the data directory. From it, export the coverage evidence:
      the `setup_coverage` rows (state, max_gap_seconds observed,
      sample counts) and the `price_ticks` span for the same period.
- [ ] Note any broker-side outages or terminal disconnects in the same
      window (MT5 Journal tab) so legitimate gaps are explainable.

## How the thresholds would be assessed
- [ ] Distribution check: plot/tabulate the observed in-window gap
      distribution for resolved setups. The 300 s default is supported
      only if normal operation (excluding documented outages/breaks)
      rarely produces in-window gaps above it; session breaks are
      expected to exceed it and are handled as window boundaries, not
      coverage failures — confirm the recorded states reflect that.
- [ ] False-insufficient rate: setups classified
      `insufficient-or-unknown` whose crossing is visible in the raw
      tick export should be near zero; each one is evidence the gap
      threshold (or the sampling cadence) is too strict.
- [ ] False-observed check: sample 20 `observed-crossing` setups and
      verify the crossing tick exists in the broker tick export within
      the recorded window.
- [ ] `min_samples = 2`: confirm resolved setups in normal operation
      essentially always carry >= 2 samples in-window; if the feed's
      tick cadence makes 2 samples unreliable at the edges, record the
      observed minimum distribution before changing anything.

## Recording the outcome
- [ ] Record: feed/broker, dates covered, number of resolved setups,
      observed gap percentiles, false-insufficient count, and the
      decision — thresholds CONFIRMED (with the data summary attached)
      or ADJUSTED (new values + the same evidence). Until this section
      is filled in for a release, the thresholds stay labelled
      provisional in the code and in the UI copy.

Result: NOT RUN · Feed: __________ · Dates: __________ · Notes: __________
