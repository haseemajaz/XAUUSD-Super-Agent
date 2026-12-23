# XAUUSD Super Agent Research — v2.5.171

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

## What v2.5.171 changes

Bundles A→C from the v2.5.171 improvement audit ("do it all").
No behaviour change to the research engine, safety boundary, or
thresholds; DB schema stays v7; routes stay 36 (no new route).
No browser-edition bundle: the v2.5.152 browser polish stands and
the Pages staged set is still exactly six files.

- **Scanner CLI argument validation (Bundle A).**
  `scanner.py parse_args()` took `--interval`, `--minconf`,
  `--mingrade`, `--cooldown`, `--bars`, `--risk-pct`,
  `--max-spread`, `--max-daily-loss-pct`, `--symbol` and `--tfs`
  with no range or shape check, and `__main__` caught only
  `sqlite3.DatabaseError` around `XAUUSDScanner(...).start()`.
  The downstream validators raise good `ValueError`s
  (`SignalFilter` min_confidence [0,100] and min_grade A/B/C/D/X;
  `RiskManager` risk_pct / max_daily_loss_pct / max_spread;
  `MT5Feed` nonempty symbol and bars > 0; `AlertDeduplicator`
  cooldown > 0), so on a Windows machine with MT5 present an
  out-of-range flag surfaced as a raw `ValueError` traceback.
  On this Linux box the MT5-missing gate exits first, which is
  why no earlier study caught it; `--interval 0` / `-5` and
  `--tfs ""` have no validator anywhere at all. The fix validates
  at the boundary, in `parse_args()` itself, with argparse
  `type=` validators (exit 2, usage error) — the same shape
  `parse_args` already uses for `--webhook-url` /
  `--webhook-events` — so the refusal is identical on Windows
  and on this box, firing before the MT5 gate. Bounds mirror
  the downstream validators exactly: risk_pct and
  max_daily_loss_pct are (0, 100] (`RiskManager` rejects 0),
  min_confidence is [0, 100], max_spread is >= 0, cooldown /
  bars / interval are positive integers. Subprocess-level tests
  prove all fourteen shapes and guard the healthy args reaching
  the MT5 gate. The Windows end-to-end traceback is
  code-verified, not live-run — stated plainly, not claimed as
  observed.

- **Ledger wrong-schema guidance (Bundle B).**
  `TradeLedger._check_initial_schema` deliberately raises
  `RuntimeError` for a newer schema ("Ledger schema 7 is newer
  than supported 3") and for a research database ("Web research
  database is not a paper ledger; select the correct isolated
  database"), but `ledger_cli.main()` caught only
  `sqlite3.DatabaseError`. All four commands tracebacked
  identically, exit 1, on a valid SQLite DB with the wrong
  schema — an easy operator mistake, since `scanner.db` and
  `super_agent.db` both live in `data/`. `RuntimeError` now
  joins the catch and the shared recovery guidance carries the
  message, exit 1, file untouched. Subprocess-level tests prove
  both refusal shapes across all four commands and guard the
  healthy ledger.

- **Snapshot name length guidance (Bundle C).**
  `_validate_snapshot_name` (v2.5.166 L1) rejected separators,
  absolute paths and "." / "..", but not length — and
  `cmd_create` calls `dest.exists()` outside the guarded
  `snapshot_data_dir` try, while `cmd_restore` calls
  `_resolve_snapshot` -> `candidate.exists()` unguarded too.
  A 300-char `--name` raised `OSError: [Errno 36] File name too
  long` from the unguarded `Path.exists()` call, exit 1,
  nothing created, on both `create` and `restore`. A 255-byte
  name creates cleanly, so the boundary is the filesystem's
  255-byte filename limit. The validator now rejects a name
  whose UTF-8 byte length exceeds 255 with the same
  `ValueError` the separator check raises, so `create` refuses
  through its existing one-line path; `restore` validates bare
  names through the same validator before resolving (a path
  argument still resolves as-is, with its own `OSError`
  guided). Subprocess-level tests prove both refusals, pin
  the UTF-8 byte length (100 "€" = 300 bytes refused), and
  guard the 255-byte create and restore by path.

## Verification status

- Python suite: 5,060 tests (1 skipped locally — the read-only
  directory doctor test, which cannot run as root and runs on
  CI); Node desktop 132, browser core 13; browser-edition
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
