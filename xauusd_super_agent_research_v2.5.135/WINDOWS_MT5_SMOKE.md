# Windows + MT5 smoke checklist — the one remaining manual gate

Everything else in v2.5.136 is verified by the automated suites (Python
unittest, Node headless, ruff, release manifests). The checks below need a
real Windows machine with MetaTrader 5 and cannot be automated from the
build sandbox. Run them once per release, on a **DEMO** account, and record
the result at the bottom of this file.

Release: v2.5.136 · Machine: __________ · MT5 build: ______ · Date: ______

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
