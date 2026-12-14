# XAUUSD Super Agent Research — v2.5.155

Research-only gold (XAUUSD) analysis. **Execution remains disabled**:
`execution_enabled` is `False` everywhere and there is no order path.

## Setup (Windows)

1. Install Python 3.12 and MetaTrader 5 (DEMO account).
2. Run `SETUP_WINDOWS.bat` (installs the pinned `requirements.txt` and runs
   a pip-audit vulnerability check).
3. Before first run — or whenever something won't start — run
   `python doctor_cli.py`: a read-only pre-flight checklist (18 checks:
   Python, dependencies, MetaTrader5, both databases, data folder, port,
   setup-doc files, webhook configuration and event selection, the
   recorded webhook outcome history, the scan-cycle journal, the
   journal trends/streak line, and the provisional quote-coverage
   thresholds with observed extremes) with PASS / WARN / FAIL lines
   and what to do about each. It changes nothing, sends nothing,
   and never prints a webhook URL. The doctor accepts an explicit
   opt-in `--prune-journal-days N` to prune old scan cycles (see
   below); the default doctor run deletes nothing.
4. Start the web app with `START.bat` (or `python server.py`) and
   open http://localhost:5000. The standalone scanner is
   `python scanner.py`.

## What v2.5.155 changes

Bundles A→B→C from the v2.5.155 improvement audit ("do it all").
No behaviour change to the research engine, safety boundary, or
thresholds; DB schema stays v7; routes stay 36 (no new route).
No browser-edition bundle: the v2.5.152 browser polish stands and
the Pages staged set is still exactly six files.

- **Honesty + cost (Bundle A).** The cycles route computes
  `summary.trends` only when asked (`?trends=1`; empty, repeated
  or unknown is a 400, and trends is JSON-only — asking for it
  with a CSV export is a 400 rather than a silently ignored
  parameter) and caches the computed payload server-side for one
  poll interval (30s), so the default poll executes no trends
  query at all; a failed read is never cached, so a later ask
  retries it. The panel asks on a slower cadence (every 4th 30s
  refresh) and keeps the last fetched aggregate for up to 5
  minutes. The saving is demand + cache, not an index: the SQL
  prefilter still full-scans in SQLite (`julianday()` defeats
  any plain index) and no schema change was made. The flaky
  arrival-order assertion now asserts the multiset instead of
  the ordered list. The excluded-row wording names its
  bounded-read scope ("excluded from trends within the served
  windows") in the panel and the digest. A run with no streak
  age renders no line in the panel and "unavailable" in the
  digest, never "Current run". The streak walk is time-ordered
  (`started_utc` DESC, rowid DESC tiebreak) instead of
  rowid-ordered, so an out-of-order insert cannot invert the
  reported run.
- **Outcome-history window filter + show-more (Bundle B).**
  GET `/api/webhook/outcomes` gains `?window=` (24h/7d/30d, the
  journal's window discipline: a look-back from the reader's
  clock, inclusive below and at now above, so a record exactly
  at the bound is in and a future-dated record belongs to no
  past window; empty, repeated or unknown is a 400, the same
  discipline as `?event=`). Window and event combine, limit
  applies after both filters, and the payload echoes the window
  as `window` plus the exact bound it resolved to as
  `since_utc` (both null when unwindowed); total/count describe
  the windowed matching records in the bounded tail read only,
  with `truncated` still disclosing the cap. The CSV form takes
  the same window, so its headers and truncation marker
  describe the same windowed matching set. The dashboard panel
  gains time-window chips (persisted, validated, like the event
  chips) and a "show more" button that fetches limit=100 on
  demand — bounded at the route's 100-row cap, no pagination
  past it — and the CSV download link mirrors the window and
  event selection.
- **Digest/doctor parity (Bundle C).** The doctor prints a
  journal-trends line: per-window totals and the ready/withheld
  run from the same `journal_trends()` aggregation the panel
  and the digest use, with the stale-run wording ("Latest run",
  WARN) and the excluded-row disclosure. The doctor is a
  one-shot CLI, so computing trends there pays no per-poll cost
  and leaves the server's on-demand/cached discipline
  untouched; it reads through its own read-only `--data-dir`
  URI and stays read-only (no pruning unless its existing
  opt-in flag is given). The doctor's whole-journal read counts
  every future-dated or unparseable row, so its line carries no
  "within the served windows" qualifier. The digest shows the
  ready/withheld split per window from the same by-state bucket
  (a malformed bucket renders the section unavailable; an
  unrecognised state is stated per window, never echoed).
  Doctor checks go 17 -> 18.

## Verification status

- Python suite: 4,852 tests (1 skipped locally — the read-only
  directory doctor test, which cannot run as root and runs on
  CI); Node desktop 114, browser core 13; browser-edition
  Python 3; ruff and pip-audit clean (counts also generated by
  the release builder into `release_info.json`).
- Playwright browser suites: set up but **not run** — the Chromium
  download was not attempted; the suites remain a user-gated
  manual gate, so panel rendering and Chart.js rendering are
  headless-unverified.
- Windows/MT5 acceptance: manual — see `WINDOWS_MT5_SMOKE.md`,
  which also carries the real-feed coverage-threshold validation
  procedure (thresholds remain provisional until it is run) and
  the MetaTrader5 package version check (pin 5.0.6231, bumped
  for cp312 installability in v2.5.151, not yet accepted on
  Windows; see `requirements.txt`).
- MT5 allowlist guard: deeper evasion remains **unprobed, not
  clean** — the existing recursive + `getattr`-shape scan from
  v2.5.152 stands, mutation-proven only for the cases tested
  there; do not claim it clean.
