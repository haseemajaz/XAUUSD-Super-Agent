# XAUUSD Super Agent Research

[![ci](https://github.com/haseemajaz/XAUUSD-Super-Agent/actions/workflows/ci.yml/badge.svg)](https://github.com/haseemajaz/XAUUSD-Super-Agent/actions/workflows/ci.yml)

Research/shadow-only analysis for gold (XAUUSD): pattern scanning, setup
scoring, backtesting, a paper-trade ledger, and a scan-cycle journal that
records what completed, what was interrupted, and what recovered.

> **Hard safety boundary:** this project has no trade-execution path. There
> is no `order_send` call in the application, `execution_enabled` is
> hard-coded to `False`, and the software cannot place trades. Signals,
> alerts, paper trades, and exports are research records—not orders or
> financial advice.

The current application release is **v2.5.171**.

![Browser edition market overview (dark theme)](validation_previews/refresh_revision/dark-1280-fresh.png)

*The static browser edition's market overview, captured with synthetic
demo data (the straight-line $3,000 series is a fixture, not a market
price). Prices there are indicative reference rates, not broker quotes.
No fresh capture of the desktop dashboard exists yet; that waits for
the Windows acceptance pass.*

## What it does

- Scans XAUUSD market structure and candidate setups, scores them, and keeps
  the evidence behind each result available for review.
- Runs backtests and records admitted setups in a paper-trade ledger.
- Journals every scan cycle. The dashboard distinguishes committed cycles,
  cycles committed after recovery, recovered-incomplete cycles, and cycles
  still in progress, including heartbeat age, with state and time-window
  (24 hours / 7 days / 30 days) filters that never relabel a cycle.
  The panel's Download CSV link (or `GET /api/system/cycles?format=csv`
  with the same filters, limit capped at 500) exports the filtered
  journal with states verbatim, spreadsheet formula-injection
  escaping, and any truncation marked in the file — never silent.
  The panel and the JSON form also state the matching total (both
  filters) with a by-state breakdown scoped to the time window
  only — the state filter is ignored for that breakdown and the
  panel says so.
- Classifies analytics packets honestly—for example, verified/ready,
  partially verified, preliminary, empty, or unavailable—rather than
  presenting incomplete evidence as settled performance.
- Provides a local Flask dashboard with a read-only scan-journal panel,
  analytics, radar and terminal views, plus a standalone scanner and a
  legacy Tkinter GUI.
- Sends optional webhook notifications for admitted paper setups and
  journal recovery events. Webhooks are **off by default**; nothing is sent
  until a URL is configured. Per-event toggles
  (`--webhook-events` / `XAUUSD_ALERT_WEBHOOK_EVENTS`, all events on by
  default) and a scanner `--webhook-test` ping make the channel
  operable; delivery outcomes are logged host-only and recorded
  at dispatch in `data/webhook_outcomes.jsonl` (timestamp, event,
  outcome, host only, error/reason class, scanner/web process;
  bounded prune; failures counted independently of the
  rate-limited log warning), tailed by the doctor and counted in
  the digest (by outcome, event and process, with the latest
  record). The dashboard shows the web app's own webhook
  configuration (host only, enabled events) with scanner flags
  labelled as separate and not shown, plus the recorded outcome
  counts covering both the scanner and the web app, labelled as
  such.
- Generates a self-contained HTML research digest with `digest_cli.py`.
- Includes `doctor_cli.py`, a read-only first-run and troubleshooting
  checklist for Python, dependencies, MetaTrader 5, databases, folders,
  ports, setup documentation, webhook configuration, the
  scan-cycle journals in both databases (state counts, oldest
  staged age, future-dated/unparseable start stamps), and the
  provisional quote-coverage thresholds with their observed
  extremes.

## Architecture

The desktop/research application uses:

- **Python 3.12** (64-bit on Windows)
- **Flask**, bound to loopback by default, with 36 routes
- **MetaTrader 5** as the desktop market-data feed
- **SQLite**, with research-database schema v7
- A standalone scanner, web dashboard, and Tkinter GUI

The separate browser edition is a static, indicative-price viewer. It uses
vendored Chart.js and deliberately contains no scanner logic, MT5
connectivity, signals, alerts, or execution capability. See the
[browser edition README](browser_edition/README.md) for its data source and
limitations.

## Quick start (Windows desktop edition)

You need 64-bit Python 3.12 and MetaTrader 5. A demo account is the intended
way to evaluate the feed integration. A packaged slim zip is attached to
the [latest GitHub release](https://github.com/haseemajaz/XAUUSD-Super-Agent/releases/latest)
(SHA-256 in the release notes); cloning this repository works too.

From the repository root:

```bat
cd xauusd_super_agent_research_v2.5.135
SETUP_WINDOWS.bat
.venv\Scripts\python.exe doctor_cli.py
START.bat
```

Then open <http://127.0.0.1:5000>. The standalone scanner can be started
from the same folder with:

```bat
.venv\Scripts\python.exe scanner.py
```

Start with the [v2.5.171 setup guide](xauusd_super_agent_research_v2.5.135/START_HERE_v2.5.171.md)
for the complete first-run sequence. The root [START_HERE.md](START_HERE.md)
is the historical complete-package guide and explains the two editions.

## Browser edition

**Live demo:** <https://haseemajaz.github.io/XAUUSD-Super-Agent/> — the
static browser edition, deployed from `main` by
[`.github/workflows/pages.yml`](.github/workflows/pages.yml) as an
allowlist of its four public assets, the vendored Chart.js, and its
licence. It shows indicative reference prices only: it contains no
scanner logic, MT5 connectivity, signals, alerts, or execution
capability, and nothing from the desktop application is published there.

To run it locally instead: on Windows, open
`browser_edition/START_BROWSER_WINDOWS.bat`. On macOS or
Linux, run:

```sh
sh browser_edition/START_BROWSER_MAC_LINUX.sh
```

The launcher serves the edition locally. It needs internet access for its
public indicative reference feed; those prices are not broker candles or
executable quotes.

## Running more than one symbol

The web application is single-symbol by construction. For additional
symbols, run one standalone scanner instance per symbol, each from its own
copy of the whole package folder. A scanner can select a specific MT5
terminal copy with `--terminal` and assert the expected account with
`--login`; no MT5 password is accepted, stored, or logged. The full recipe,
including per-instance ledgers and webhooks, is in
[DOCS.html](xauusd_super_agent_research_v2.5.135/DOCS.html) under
“Running more than one symbol.”

## Repository layout

| Path | Contents |
| --- | --- |
| [`xauusd_super_agent_research_v2.5.135/`](xauusd_super_agent_research_v2.5.135/) | Desktop/research application, scanner, dashboard, CLIs, tests, and current documentation. The folder name is historical; the application inside is v2.5.171. |
| [`browser_edition/`](browser_edition/) | Static indicative-price browser edition and its tests. |
| [`tools/`](tools/) | Repository tooling, including the Playwright suite runner. |
| [`archive/`](archive/) | Historical integrity and security reports. |
| [`validation_previews/`](validation_previews/) | Validation screenshots and preview material. |

## Tests and verification status

From the desktop project folder:

```sh
python -m unittest discover -s tests
node --test tests/*.test.cjs
```

From the repository root, the browser core tests are:

```sh
node --test browser_edition/tests/core.test.cjs
```

The current verified counts are **5,039 Python tests**, **132 Node desktop
tests**, and **13 browser-core tests**. The repository also contains **47
Playwright suites**, but they have **not yet been executed**; Chromium still
needs to be installed and the suites run as a separate manual gate. Native
Windows/MT5 acceptance and a real-feed validation season also remain manual
verification steps, so the provisional quote-coverage thresholds should not
be treated as live-validated.

## Documentation

- [Current setup guide](xauusd_super_agent_research_v2.5.135/START_HERE_v2.5.171.md)
- [Application documentation](xauusd_super_agent_research_v2.5.135/DOCS.html)
- [Changelog](xauusd_super_agent_research_v2.5.135/CHANGELOG.md)
- [Windows/MT5 smoke checklist](xauusd_super_agent_research_v2.5.135/WINDOWS_MT5_SMOKE.md)
- [Browser edition README](browser_edition/README.md)
- [Third-party notices](xauusd_super_agent_research_v2.5.135/THIRD_PARTY_NOTICES.md)

## License

Licensed under the [Apache License 2.0](LICENSE).

Vendored Chart.js remains under its MIT License; see the
[third-party notices](xauusd_super_agent_research_v2.5.135/THIRD_PARTY_NOTICES.md)
and [browser-edition vendor note](browser_edition/VENDOR.md).
