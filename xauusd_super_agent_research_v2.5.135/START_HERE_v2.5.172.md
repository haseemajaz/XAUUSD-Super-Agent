# XAUUSD Super Agent Research — v2.5.172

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

## What v2.5.172 changes

Bundles A→D from the v2.5.172 improvement audit ("do it all").
No behaviour change to the research engine, safety boundary, or
thresholds; DB schema stays v7; routes stay 36 (no new route).
Bundle D bumps the vendored Chart.js 4.6.3 → 4.6.4; the Pages
staged set is still exactly six files.

- **Fix the v2.5.171 Bundle A test path (Bundle A, test-only).**
  v2.5.171 shipped with CI red — a test bug, not a product bug.
  `tests/test_v25171_bundle_a.py:35` hard-coded
  `VENV = Path("/home/hatch/.xau-venv/bin/python")`, which does
  not exist on the GitHub runner: CI #45 tag and #46 main both
  failed in the python job only, 12 errors, all in
  `ScannerCliValidationTests` with `FileNotFoundError`, while
  the local gate stayed green only because the venv exists on
  this box. The fix uses `sys.executable` — the interpreter
  running the suite, on every machine. The v2.5.171 release
  itself published 2026-12-24 19:51 PKT as Latest with the
  digest matching exactly, so the release notes' "CI green"
  line is wrong for v2.5.171 and is corrected by this fix; the
  tag v2.5.171 move, zip rebuild and release-asset update are
  the publish step's job.

- **Snapshot create file-valued dest guidance (Bundle B).**
  `snapshot_cli.py cmd_create()` guards the name (v2.5.166 L1,
  v2.5.171 L3) and the library call (v2.5.165 L1, v2.5.167 L3),
  but the pre-flight inventory ran outside any try:
  `dest.exists()` is true when `snapshots/<name>` is a regular
  file, and `dest.iterdir()` then raised a raw
  `NotADirectoryError` traceback, exit 1. Every sibling shape
  is already clean, so this is a one-line gap: iterate only
  when the destination is a directory. A file-valued dest falls
  through to `snapshot_data_dir`, whose own `iterdir` raises
  `NotADirectoryError` — an OSError the existing catch already
  guides into "Snapshot create refused", exit 1, nothing
  created. Subprocess-level tests prove the refusal, guard the
  non-empty-dir refusal and the healthy create.

- **research_backtest numeric/control validation (Bundle C).**
  `research_backtest.py main()` guards the input load (exit 2
  via `parser.error`) and the output write (v2.5.169 L1), but
  `BacktestConfig` construction and the walk-forward /
  single-run execution sat outside any catch. `--spread nan` /
  `-1`, `--slippage inf`, `--commission -1`,
  `--walk-forward --train-bars -1` and `--walk-forward
  --selection-validation-fraction 2` all exited 1 with a raw
  `ValueError` traceback, nothing written. The config
  construction and run are now wrapped in a `ValueError` catch
  printing `research_backtest: <message>`, exit 1 — the same
  class as the v2.5.169 B `backtest.py` precedent. In
  single-run mode the walk controls are inert (provenance
  only), so only the walk-forward shapes traceback.
  Subprocess-level tests prove all six refusals and guard the
  healthy run.

- **Chart.js 4.6.3 → 4.6.4 vendored bump (Bundle D).**
  Chart.js 4.6.4 released 2026-12-24 11:44 UTC, bugfix +
  performance patch only, no security fix in the notes. The
  vendored `dist/chart.umd.js` was replaced with the
  registry-verified file (tarball `dist.integrity` sha512 and
  `dist.shasum` both match the registry metadata for
  Chart.js 4.6.4): 225,793 bytes, SHA-256
  `00b420295b61f4b3828c7fa0cce0498028597240923b3576d34242ae5a752fb4`.
  Guard pins updated (size/hash/version) and the Node-load API
  surface is unchanged in 4.6.4. Licence file replaced with the
  4.6.4 package's LICENSE.md, headed "Chart.js 4.6.4"; the
  copyright line is still 2014-2024 Chart.js Contributors.
  Provenance in `browser_edition/VENDOR.md` and
  `THIRD_PARTY_NOTICES.md`. No user-visible demo change is
  claimed for it.

## Verification status

- Python suite: 5,070 tests expected (5,060 baseline + 3 new
  Bundle B + 7 new Bundle C; 1 skipped locally — the read-only
  directory doctor test, which cannot run as root and runs on
  CI); Node desktop 132, browser core 13; browser-edition
  Python 3; ruff and pip-audit clean (counts also generated by
  the release builder into `release_info.json`). Final gate to
  confirm.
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
