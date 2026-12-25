# XAUUSD Super Agent Research — v2.5.173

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

## What v2.5.173 changes

Bundles A→C from the v2.5.173 improvement audit ("do it all").
No behaviour change to the research engine, safety boundary, or
thresholds; DB schema stays v7; routes stay 36 (no new route).
All three findings are the same traceback class as v2.5.164–172:
an invalid operator input surfaces a raw traceback instead of
the project's one-line refusal. Each fails closed — nothing is
written — the defect is the traceback, not a write. Two of the
three are `OverflowError`, a type no earlier audit probed: the
guards throughout the CLI surface catch `ValueError`/`OSError`
and never `OverflowError`.

- **Digest period overflow guidance (Bundle A).**
  `digest_cli.py main()` guards the period parse with `except
  ValueError`, but `parse_period` builds a `timedelta` from the
  amount and `timedelta` raises `OverflowError`, not
  `ValueError`, past its range — and the range is narrower than
  it looks: even the maximum `timedelta` overflows later, when
  `collect()` resolves the window against the current date
  (`999999999d` is a legal `timedelta`, but now minus it is
  past `datetime.min`). `999999999999999999999d`,
  `1000000000d`, `999999999d` and `999999999999999999999h` all
  exited 1 with a raw `OverflowError` traceback. The fix
  converts both `OverflowError` shapes inside `parse_period`
  into the `ValueError` the caller already turns into the
  exit-2 usage refusal, naming the period — the
  `gold_intelligence._age_window` precedent ("max_age_hours
  exceeds supported duration"). Subprocess-level tests prove
  all four refusals and guard `--period 0d` (still exit 2)
  and `--period 100000d` (still exit 0).

- **Doctor port range + prune retention hardening (Bundle B).**
  `doctor_cli.py check_port()` binds `127.0.0.1:<port>` and
  catches only `OSError` (the in-use shape → WARN), so
  `--port -1`, `65536` and `999999` raised a raw `OverflowError`
  from `bind()` after the other 17 checks had already printed.
  The fix validates 0–65535 at the boundary in `main()`
  (exit 2, the same shape as `--port abc`). The prune failure
  line also named the store instead of the flag value:
  `--prune-journal-days 999999999999999999999` failed closed
  with an honest line and nothing deleted, but said "research
  journal unavailable" without ever naming the out-of-range
  value; both stores' failure lines now name the requested
  retention. Subprocess-level tests prove the three port
  refusals, guard `--port abc` (still exit 2) and `--port 0` /
  `5000` (still PASS), and prove the huge prune names the value
  with nothing deleted.

- **Snapshot restore manifest read guidance (Bundle C).**
  `cmd_restore()` (`snapshot_cli.py`) catches only `ValueError`
  from `restore_data_dir`, but `_verify_manifest()`
  (`data_snapshot.py`) read files without guarding `OSError`:
  the manifest read and the per-file hash open both assumed a
  regular file. A snapshot whose `manifest.json` is a directory,
  or whose manifest lists a directory as a file, escaped as a
  raw `IsADirectoryError` traceback, exit 1, live data
  untouched. The fix catches `OSError` in `_verify_manifest`
  into the library's `ValueError` refusal contract — the same
  contract `_backup_db` and `_db_schema_version` already keep
  — so restore refuses guided ("Restore refused: ...", exit 1)
  and any future caller of `restore_data_dir` is protected too.
  Subprocess-level tests prove both directory refusals and
  guard the int-hash and missing-file refusals and the healthy
  restore.

## Verification status

- Python suite: 5,089 tests expected (5,070 baseline + 6 new
  Bundle A + 8 new Bundle B + 5 new Bundle C; 1 skipped locally
  — the read-only directory doctor test, which cannot run as
  root and runs on CI); Node desktop 132, browser core 13;
  browser-edition Python 3; ruff and pip-audit clean (counts
  also generated by the release builder into
  `release_info.json`). Final gate to confirm.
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
