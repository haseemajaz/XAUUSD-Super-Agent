# Changelog

All notable changes from v2.5.136 onward are recorded here.
Per-version changelogs up to v2.5.135 are preserved in `archive/`
(see `ARCHIVE_POLICY.md`).

## v2.5.175

Bundles A and B from the v2.5.175 improvement audit, picked
("do it all"). The audit re-verified the v2.5.174 surface (Bundle
A flask-cors 6.1.0 + numpy 2.6.0 holds live: the CVE shape is
closed on 6.1.0, numpy sanity correct on 2.6.0) and probed fresh
ground — digest collect() on a corrupt scanner.db, snapshot
restore with a hash-mismatched manifest, snapshot list with a
subdirectory inside snapshots/, snapshot name boundary (255
creates, 256 refuses guided), --output to an existing directory
for tick_replay / research_backtest / demo_report, scanner
--webhook-url garbage, ledger --limit 0 / -5, tick_replay inverted
window, all CLIs --help, GUI smoke 40 s — and found 0 High,
0 Medium, 2 Low and 20 Infos, both findings live-reproduced.
Nothing carried: v2.5.174 shipped all green (release published
2026-12-31 15:04 PKT as Latest, digest matched exactly; CI #51
main and #52 tag green; fresh Pages run #24 green in 41 s, demo
serving v2.5.174). No probe litter this cycle: no live scanner
--webhook-test, no export_to_json against the real tree, no
research_backtest healthy run without --output to scratch.
Research-only safety boundary unchanged: execution remains
disabled everywhere; no execution path added; DB schema stays v7;
routes stay 36. Coverage thresholds remain provisional and
unchanged. The Playwright Chromium download was not attempted;
panel/chart rendering stays headless-unverified. The MT5
allowlist guard's deeper evasion remains **unprobed, not clean**
(see "Honest gaps" below) — do not claim it clean. All six
Actions pins re-verified live this cycle — no drift. Chart.js
4.6.5 carries no security fix, so nothing in this study warrants
a ping under the dependency security watch.

- Bundle A (research_backtest --help guidance):
  research_backtest.py:100 had a bare 90% in a help string;
  argparse's _expand_help formats help text with %, so --help
  exited 1 with a raw TypeError traceback (TypeError: %o format:
  an integer is required, not dict) before printing anything.
  It was the only bare-% help string in the whole tree; every
  other CLI's --help exits 0. Fix: 90%%, the scanner.py:1158
  precedent. Subprocess regression tests prove --help and -h
  exit 0 and print the usage.

- Bundle B (Chart.js 4.6.4 → 4.6.5 vendored bump): Chart.js
  4.6.5 released 2027-01-01 19:08 UTC, performance + bug fixes
  only, no security fix, no CVE in the release notes. The
  vendored file was verified against the registry metadata
  before swapping (tarball sha512 integrity + shasum both
  match): 232,751 bytes, SHA-256
  51c7d79f7ab6cd5d8e1303729f05fef01beaeabef1806b55b3fc545308cdf2b8.
  Guard pins updated and the Node-load API surface is unchanged.
  Licence file replaced with the 4.6.5 package LICENSE.md,
  headed "Chart.js 4.6.5". One vendoring note: the 4.6.5 package
  declares "type": "module", so requiring its dist/chart.umd.js
  from inside the extracted package scope loads it as ESM; the
  vendored copy sits outside any such package scope and loads as
  CommonJS, as the guard test proves.

## v2.5.174

Bundle A from the v2.5.174 improvement audit, picked
("do it all"). The audit re-verified the v2.5.173 surface (Bundle
A digest period overflow guidance holds live; Bundle B doctor
port range + prune retention hardening holds live; Bundle C
snapshot restore manifest read guidance holds live) and probed
fresh ground — snapshot name edges, backtest.py huge args,
research_backtest control edges, ledger_cli degraded shapes,
research_backtest input edges, fib_fvg / tick_replay / demo_report
--output to an existing directory, digest period units,
build_release --output to an existing directory, scanner huge
args, serve_browser live HTTP — and found 0 High, 0 Medium, 1 Low
and 20 Infos, all findings live-reproduced. Nothing carried:
v2.5.173 shipped all green (release published 2026-12-31 14:17
PKT as Latest, digest matched exactly; CI #49 tag and #50 main
green; fresh Pages run #23 green in 36 s, demo serving v2.5.173).
No probe litter this cycle: no live scanner --webhook-test, no
export_to_json against the real tree. Research-only safety
boundary unchanged: execution remains disabled everywhere; no
execution path added; DB schema stays v7; routes stay 36.
Coverage thresholds remain provisional and unchanged. The
Playwright Chromium download was not attempted; panel/chart
rendering stays headless-unverified. The MT5 allowlist guard's
deeper evasion remains **unprobed, not clean** (see "Honest gaps"
below) — do not claim it clean. All six Actions pins re-verified
live this cycle — no drift.

- Bundle A (dependency refresh): flask-cors 6.0.5 → 6.1.0 fixes
  CVE-2026-160572 (whole-origin regex matching): regex origins
  now require a full match against the entire Origin header
  instead of a prefix match, so look-alike suffix domains are no
  longer accepted. This project passes operator-supplied
  $XAUUSD_CORS_ORIGINS strings to CORS() in server.py:109-116,
  and flask-cors compiles regex-like strings — so an operator who
  enabled CORS with an unanchored origin (e.g.
  r"https?://example\\.com") was prefix-matched:
  https://example.com.evil.test was accepted as a cross-origin
  caller of the research server. Live-reproduced on 6.0.5 (the
  evil origin was echoed back in Access-Control-Allow-Origin)
  and refused on 6.1.0. The default is safe (the variable is
  empty, CORS stays off), hence Low, not Medium. numpy 2.5.5 →
  2.6.0, the first minor since the pinned 2.5.5; it postdates
  pandas 3.1.2 / scipy 1.18.1, so the bump is proven by the full
  gate (5,097 tests green) rather than assumed. Pin surfaces
  updated everywhere they are named (requirements.txt and the
  two pinned test surfaces). Test-client tests prove the
  full-match behaviour (exact origin accepted, both look-alike
  suffix domains refused, unrelated origin refused, literal
  origins still exact) plus the pin assertions and numpy sanity
  checks.

## v2.5.173

Bundles A→C from the v2.5.173 improvement audit, picked
("do it all"). The audit re-verified the v2.5.172 surface (Bundle
A CI test fix holds live; Bundle B snapshot create file-valued
dest guidance holds live; Bundle C research_backtest validation
holds live; Bundle D Chart.js 4.6.4 holds live, still the latest)
and probed fresh ground — the remaining 23 server routes with
rows via the Flask test client (all 36 routes now probed with
rows across v2.5.172 and this cycle), fib_fvg duplicate columns
after rename, tick_replay timestamp edges, doctor port edges,
demo_report malformed audit, ledger_cli --db as a directory,
snapshot_cli --data-dir as a file, snapshot create degraded
shapes, a 25 s GUI smoke under xvfb, doctor --prune-journal-days
huge — and found 0 High, 0 Medium, 3 Low and 19 Infos, all
findings live-reproduced. Nothing carried: v2.5.172 shipped all
green (release published 2026-12-24 20:48 PKT as Latest, digest
matched exactly; CI #47 main and #48 tag green; fresh Pages run
#22 green in 33 s, demo serving v2.5.172). No probe litter this
cycle: no live scanner --webhook-test, no export_to_json against
the real tree. Research-only safety boundary unchanged:
execution remains disabled everywhere; no execution path added;
DB schema stays v7; routes stay 36. Coverage thresholds remain
provisional and unchanged. The Playwright Chromium download was
not attempted; panel/chart rendering stays headless-unverified.
The MT5 allowlist guard's deeper evasion remains **unprobed,
not clean** (see "Honest gaps" below) — do not claim it clean.
No dependency drift: every pinned package is at its latest
release and Chart.js 4.6.4 is still the latest; Actions pins
other than checkout were not re-verified this cycle (the
unauthenticated GitHub API rate-limited after the first call).

- Bundle A (digest period overflow guidance):
  `digest_cli.py main()` guards the period parse with `except
  ValueError`, but `parse_period` builds a `timedelta` from the
  amount and `timedelta` raises `OverflowError`, not
  `ValueError`, past its range — and the range is narrower than
  it looks: even the maximum `timedelta` overflows later, when
  `collect()` resolves the window against the current date
  (`999999999d` is a legal `timedelta`, but now minus it is
  past `datetime.min`). `999999999999999999999d`,
  `1000000000d`, `999999999d` and `999999999999999999999h` all
  exited 1 with a raw `OverflowError` traceback, nothing
  written. Sibling shapes are clean: `--period 0d` exits 2
  ("digest: period must be positive"), `--period 100000d`
  exits 0. The fix converts both `OverflowError` shapes inside
  `parse_period` into the `ValueError` the caller already turns
  into the exit-2 usage refusal, naming the period — the
  `gold_intelligence._age_window` precedent ("max_age_hours
  exceeds supported duration"). Subprocess-level tests prove
  all four refusals and guard the `0d` and `100000d` shapes.

- Bundle B (doctor port range + prune retention hardening):
  `doctor_cli.py check_port()` binds `127.0.0.1:<port>` and
  catches only `OSError` (the in-use shape -> WARN), so
  `--port -1`, `65536` and `999999` raised a raw `OverflowError`
  from `bind()` after the other 17 checks had already printed.
  The fix validates 0–65535 at the boundary in `main()` (exit
  2, the same shape as `--port abc`). The prune failure line
  also named the store instead of the flag value:
  `--prune-journal-days 999999999999999999999` failed closed
  with an honest line and nothing deleted, but said "research
  journal unavailable" without ever naming the out-of-range
  value; both stores' failure lines now name the requested
  retention. Subprocess-level tests prove the three port
  refusals, guard `--port abc` (still exit 2) and `--port 0` /
  `5000` (still PASS), and prove the huge prune names the value
  with nothing deleted.

- Bundle C (snapshot restore manifest read guidance):
  `cmd_restore()` (`snapshot_cli.py`) catches only `ValueError`
  from `restore_data_dir`, but `_verify_manifest()`
  (`data_snapshot.py`) read files without guarding `OSError`:
  the manifest read and the per-file hash open both assumed a
  regular file. A snapshot whose `manifest.json` is a directory,
  or whose manifest lists a directory as a file, escaped as a
  raw `IsADirectoryError` traceback, exit 1, live data
  untouched. Sibling shapes are clean: a manifest listing a
  non-string hash (int) refuses guided ("Snapshot file failed
  hash verification"), a manifest listing a missing file refuses
  guided ("Snapshot is missing scanner.db"), create with a
  directory/garbage DB refuses guided, list with a directory DB
  exits 0. The fix catches `OSError` in `_verify_manifest`
  into the library's `ValueError` refusal contract — the same
  contract `_backup_db` and `_db_schema_version` already keep
  — so restore refuses guided ("Restore refused: ...", exit 1)
  and any future caller of `restore_data_dir` is protected too.
  Subprocess-level tests prove both directory refusals and
  guard the int-hash and missing-file refusals and the healthy
  restore.

## v2.5.172

Bundles A→D from the v2.5.172 improvement audit, picked
("do it all"). The audit re-verified the v2.5.171 surface (Bundle
A scanner CLI argument validation holds live; Bundle B ledger
wrong-schema guidance holds live; Bundle C snapshot name length
guidance holds live) and probed fresh ground — the server with
rows via the Flask test client (13 routes, first with-rows probe),
tick_replay NaN/inf stop/target/slippage, digest --output to an
existing directory, doctor --prune-journal-days on every degraded
data dir, ledger v3 edge shapes, demo_report / research_backtest
input edges, backtest.py beyond the audited shapes, fib_fvg
negative controls, snapshot siblings of L1, digest huge period —
and found 0 High, 0 Medium, 2 Low and 19 Infos, all findings
live-reproduced. Carried from the v2.5.171 cycle: v2.5.171 shipped
with CI red — a test bug, not a product bug. The v2.5.171 release
itself published 2026-12-24 19:51 PKT as Latest with the digest
matching exactly, Pages run #21 green, demo serving v2.5.171, but
CI #45 tag and #46 main both failed in the python job only
("Ran 5060 tests — FAILED (errors=12)", all 12 errors in
ScannerCliValidationTests with FileNotFoundError for the
hard-coded `/home/hatch/.xau-venv/bin/python` path), so the
release notes' "CI green" line is wrong for v2.5.171 and is
corrected by Bundle A here. No probe litter this cycle: no live
scanner --webhook-test, no export_to_json against the real tree.
Research-only safety boundary unchanged: execution remains
disabled everywhere; no execution path added; DB schema stays v7;
routes stay 36. Coverage thresholds remain provisional and
unchanged. The Playwright Chromium download was not attempted;
panel/chart rendering stays headless-unverified. The MT5
allowlist guard's deeper evasion remains **unprobed, not clean**
(see "Honest gaps" below) — do not claim it clean. No
dependency drift: every pinned package and all six Actions are at
their latest releases, except Chart.js 4.6.4, released
2026-12-24 11:44 UTC — the Bundle D bump below.

- Bundle A (fix the v2.5.171 Bundle A test path, test-only):
  `tests/test_v25171_bundle_a.py:35` hard-coded
  `VENV = Path("/home/hatch/.xau-venv/bin/python")` and every
  one of its 12 subprocess tests invoked that path. On the
  GitHub runner the path does not exist, so CI #45 tag
  (`51452670704`) and #46 main (`51452670886`) both failed in
  the python job only (node green), 12 errors, all in
  `ScannerCliValidationTests` with `FileNotFoundError`. The
  local gate passes only because the venv exists on this box —
  which is exactly why the failure was invisible until CI ran.
  No other test file hard-codes a machine path (verified by
  grep). The fix uses `sys.executable` — the interpreter
  running the suite, on every machine. The tag v2.5.171 move,
  zip rebuild and release-asset update are the publish step's
  job, not this implementation's; the v2.5.172 tag sits on the
  tree that includes this fix, so the new tag's CI run is the
  green one.

- Bundle B (snapshot create file-valued dest guidance):
  `snapshot_cli.py cmd_create()` guards the name (v2.5.166 L1,
  v2.5.171 L3) and the library call (v2.5.165 L1, v2.5.167 L3),
  but the pre-flight inventory ran outside any try:
  `dest.exists()` is true when `snapshots/<name>` is a regular
  file, and `dest.iterdir()` then raised a raw
  `NotADirectoryError` traceback, exit 1. Every sibling shape
  is already clean — restore with a file-valued snapshot
  refuses guided, list with `snapshots/` as a file returns
  `{"snapshots": []}` (v2.5.170 A), create with `snapshots/`
  itself as a file refuses with a guided OSError — so this is
  a one-line gap: iterate only when the destination is a
  directory. A file-valued dest falls through to
  `snapshot_data_dir`, whose own `iterdir` raises
  `NotADirectoryError` — an OSError the existing catch already
  guides into "Snapshot create refused", exit 1, nothing
  created. Subprocess-level tests prove the refusal, guard the
  non-empty-dir refusal and the healthy create.

- Bundle C (research_backtest numeric/control validation):
  `research_backtest.py main()` guards the input load
  (exit 2 via `parser.error`) and the output write (v2.5.169
  L1), but `BacktestConfig` construction and the walk-forward /
  single-run execution sat outside any catch — and
  `BacktestConfig` itself is a plain dataclass with no
  validation; the checks live in `_validated_config`
  (`event_backtester.py`) and `real_number`
  (`research_geometry.py`). `--spread nan` ("spread must be a
  finite number"), `--spread -1` ("spread outside valid
  range"), `--slippage inf`, `--commission -1`,
  `--walk-forward --train-bars -1` ("train_bars must be an
  integer >= 1") and `--walk-forward
  --selection-validation-fraction 2` all exited 1 with a raw
  `ValueError` traceback, nothing written. The config
  construction and run are now wrapped in a `ValueError` catch
  printing `research_backtest: <message>`, exit 1 — the same
  class as the v2.5.169 B `backtest.py` precedent. In
  single-run mode the walk controls are inert (provenance
  only), so only the walk-forward shapes traceback.
  Subprocess-level tests prove all six refusals and guard the
  healthy run.

- Bundle D (Chart.js 4.6.3 → 4.6.4 vendored bump):
  Chart.js 4.6.4 released 2026-12-24 11:44 UTC, bugfix +
  performance patch only, no security fix in the notes. The
  vendored `dist/chart.umd.js` was replaced with the
  registry-verified file (tarball `dist.integrity` sha512 and
  `dist.shasum` both match the registry metadata for
  `chart.js@4.6.4`): 225,793 bytes, SHA-256
  `00b420295b61f4b3828c7fa0cce0498028597240923b3576d34242ae5a752fb4`.
  Guard pins updated (size/hash/version) and the Node-load API
  surface is unchanged in 4.6.4. Licence file replaced with the
  4.6.4 package's LICENSE.md, headed "Chart.js 4.6.4"; the
  copyright line is still 2014-2024 Chart.js Contributors.
  Provenance in `browser_edition/VENDOR.md` and
  `THIRD_PARTY_NOTICES.md`. No user-visible demo change is
  claimed for it.

## v2.5.171

Bundles A→C from the v2.5.171 improvement audit, picked
("do it all"). The audit re-verified the v2.5.170 surface (Bundle
A snapshot list with snapshots/ as a file holds live; Bundle B
build_release --output write guidance holds on all three shapes
live, exit codes verified unpiped) and probed fresh ground —
scanner CLI argument shapes (17, all masked by the MT5-missing
gate on this box), ledger_cli degraded inputs and on a DB with
rows, snapshot name shapes, doctor on a file-valued data dir,
server limit edges, RiskManager corrupt state, NewsGate / audit
log garbage inputs, serve_browser live HTTP, analysis_export
errors, the browser edition — and found 0 High, 0 Medium, 3 Low
and 17 Infos, all findings live-reproduced. The first full gate
in the study ran under the study's own concurrent probe load and
tripped 7 spawn-timing tests; it was discarded as invalid and
re-run cleanly with nothing else running (5,039 OK) — never run
probes alongside a gate. No probe litter this cycle: no live
scanner --webhook-test, no export_to_json against the real tree.
Research-only safety boundary unchanged: execution remains
disabled everywhere; no execution path added; DB schema stays v7;
routes stay 36. Coverage thresholds remain provisional and
unchanged. The Playwright Chromium download was not attempted;
panel/chart rendering stays headless-unverified. The MT5
allowlist guard's deeper evasion remains **unprobed, not clean**
(see "Honest gaps" below) — do not claim it clean. No
browser-edition bundle: v2.5.152 Bundle D stands and the Pages
staged set is still exactly six files. No dependency drift:
every pinned package and all six Actions are at their latest
releases.

- Bundle A (scanner CLI argument validation):
  `scanner.py parse_args()` took `--interval`, `--minconf`,
  `--mingrade`, `--cooldown`, `--bars`, `--risk-pct`,
  `--max-spread`, `--max-daily-loss-pct`, `--symbol` and `--tfs`
  with no range or shape check, and `__main__` caught only
  `sqlite3.DatabaseError` around `XAUUSDScanner(...).start()`.
  The downstream validators raise good `ValueError`s
  (`SignalFilter` min_confidence [0,100] and min_grade
  A/B/C/D/X; `RiskManager` risk_pct / max_daily_loss_pct /
  max_spread; `MT5Feed` nonempty symbol and bars > 0;
  `AlertDeduplicator` cooldown > 0), so on a Windows machine
  with MT5 present an out-of-range flag surfaced as a raw
  `ValueError` traceback. On this Linux box the MT5-missing
  gate exits first, which is why no earlier study caught it;
  `--interval 0` / `-5` and `--tfs ""` have no validator
  anywhere at all. The fix validates at the boundary, in
  `parse_args()` itself, with argparse `type=` validators
  (exit 2, usage error) — the same shape `parse_args` already
  uses for `--webhook-url` / `--webhook-events` — so the
  refusal is identical on Windows and on this box, firing
  before the MT5 gate. Bounds mirror the downstream validators
  exactly: risk_pct and max_daily_loss_pct are (0, 100]
  (`RiskManager` rejects 0), min_confidence is [0, 100],
  max_spread is >= 0, cooldown / bars / interval are positive
  integers. The validators are closures defined inside
  `parse_args` so the standalone-exec harness (test_v2516)
  keeps working. Subprocess-level tests prove all fourteen
  shapes and guard the healthy args reaching the MT5 gate.
  The Windows end-to-end traceback is code-verified, not
  live-run.

- Bundle B (ledger wrong-schema guidance):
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
  healthy ledger. The scanner's own `TradeLedger` construction
  was deliberately not touched: the finding is scoped to
  `ledger_cli`, and catching broad `RuntimeError` around
  `XAUUSDScanner.start()` could mask real startup failures.

- Bundle C (snapshot name length guidance):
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
  guided). Subprocess-level tests prove both refusals, pin the
  UTF-8 byte length (100 "€" = 300 bytes refused), and guard
  the 255-byte create and restore by path.

## v2.5.170

Bundles A→B from the v2.5.170 improvement audit, picked
("do it all"). The audit re-verified the v2.5.169 surface (Bundle
A research/demo `--output` write guidance holds on all shapes
re-probed live; Bundle B backtest.py CLI argument validation holds
on all shapes re-probed live) and probed fresh ground — snapshot
name validation, doctor on garbage/directory-valued scanner.db,
digest period edges, digest with a corrupt webhook history, the
server on a DB with rows, position-size edges (20+ shapes),
webhook dispatch edges, tick_replay / fib_fvg argument edges,
research_snapshot seal/read edges, CSV exporters, ledger/export
with rows — and found 0 High, 0 Medium, 2 Low and 16 Infos, all
findings live-reproduced. One probe wrote four mirror files into
the real `data/` dir (`database.export_to_json` is `DATA_DIR`-
bound, not `DB_PATH`-bound); they were removed in-cycle and `git
status` is clean — never call `export_to_json` against the real
tree outside the suite without patching `DATA_DIR` too. No live
scanner `--webhook-test` was run (the v2.5.167/v2.5.168 lesson).
Research-only safety boundary unchanged: execution remains
disabled everywhere; no execution path added; DB schema stays v7;
routes stay 36. Coverage thresholds remain provisional and
unchanged. The Playwright Chromium download was not attempted;
panel/chart rendering stays headless-unverified. The MT5
allowlist guard's deeper evasion remains **unprobed, not clean**
(see "Honest gaps" below) — do not claim it clean. No
browser-edition bundle: v2.5.152 Bundle D stands and the Pages
staged set is still exactly six files. No dependency drift:
every pinned package and all six Actions are at their latest
releases.

- Bundle A (snapshot list degraded-input guidance):
  `snapshot_cli.py cmd_list()` guarded the manifest read
  (v2.5.167 L4) but the directory iteration itself was
  unguarded: `if root.exists():` is true when `snapshots/` is
  a *file*, and `root.iterdir()` then raised a raw
  `NotADirectoryError` traceback (audit L1, live-reproduced),
  exit 1. The sibling shapes are all clean — `create` with
  `snapshots/` as a file refuses cleanly, `restore` says "No
  such snapshot", and `list` with `--data-dir` a file returns
  `{"snapshots": []}` exit 0 — so this is a one-line gap:
  iterate only when the root is a directory, and a file-valued
  snapshots root lists as empty, matching the missing-dir
  shape. Subprocess-level tests prove the file-root shape and
  guard the data-dir-a-file shape and the healthy list.

- Bundle B (build_release output-write guidance):
  `build_release.py main()` resolved the output path and
  opened the zip with no guard at all — the `ZipFile`
  constructor is the first write — so `--output` under an
  existing file (`NotADirectoryError`), with a missing parent
  (`FileNotFoundError`), or pointing at an existing directory
  (`IsADirectoryError`) all printed a raw traceback (audit L2,
  all three shapes live-reproduced), exit 1, nothing written.
  This is the release-packaging step itself, and the last
  `--output`-style writer in the CLI surface still missing the
  guard: every other CLI `--output` write is now inside an
  `OSError` catch. `main()` now catches `OSError` around the
  zip write and prints a clean one-line refusal naming the
  output path (`build: cannot write <path>: <exc>`), exit 1.
  The parent is deliberately not created first: a mistyped
  release output path refuses rather than silently creating
  directories. Subprocess-level tests prove all three shapes
  and guard the healthy build.

Honest gaps (unchanged): 47 Playwright suites never executed
(gated Chromium download); Windows/MT5 native acceptance
pending, incl. MetaTrader5 5.0.6231 first native run; ≥5-day
real-feed season pending; MT5 allowlist guard deeper evasion
unprobed, not clean; cursor/keyset pagination deferred,
narrowed to unwindowed paging only; doctor paging smoke check
deferred a thirteenth time.

## v2.5.169

Bundles A→B from the v2.5.169 improvement audit, picked
("do it all"). The audit re-verified the v2.5.168 surface (Bundle
A tick_replay output-write guidance holds on all shapes re-probed
live; Bundle B fib_fvg remaining traceback shapes hold on all
shapes re-probed live) and probed fresh ground — CLI `--output`
pointing at an existing directory (tick_replay, fib_fvg, digest),
tick_replay / fib_fvg argument edges, snapshot restore/list
degraded inputs, the server on a healthy-empty DB (17 routes),
webhook dispatch with a patched DATA_DIR, serve_browser.py live
HTTP (traversal 404, wrong Host 403, POST 501, security headers),
the Tkinter GUI standalone under xvfb (first live run in an
audit), ledger/doctor on an empty-but-valid SQLite file — and
found 0 High, 0 Medium, 3 Low and 16 Infos, all findings
live-reproduced. One probe created an untracked empty `scratch3/`
dir inside the versioned tree (a relative `--output` resolved
against the versioned cwd); it was removed in-cycle and `git
status` is clean — no real-tree data file was touched, and no live
scanner `--webhook-test` was run (the v2.5.167/v2.5.168 lesson).
Research-only safety boundary unchanged: execution remains
disabled everywhere; no execution path added; DB schema stays v7;
routes stay 36. Coverage thresholds remain provisional and
unchanged. The Playwright Chromium download was not attempted;
panel/chart rendering stays headless-unverified. The MT5
allowlist guard's deeper evasion remains **unprobed, not clean**
(see "Honest gaps" below) — do not claim it clean. No
browser-edition bundle: v2.5.152 Bundle D stands and the Pages
staged set is still exactly six files. No dependency drift:
every pinned package and all six Actions are at their latest
releases.

- Bundle A (research/demo `--output` write guidance):
  `research_backtest.py main()` guarded the input load
  (`ValueError`/`OSError`/`UnicodeError`/`csv.Error` ->
  `parser.error`, exit 2) but the output write sat outside any
  catch, so `--output` to an unwritable path — under an existing
  file (`FileExistsError` from `atomic_write_json`'s `mkdir`) or
  pointing at an existing directory (`IsADirectoryError` from
  the atomic write) — printed a raw traceback (audit L1, both
  shapes live-reproduced), exit 1, nothing written.
  `demo_report.py main()` caught `ValueError` from `build_report`
  (`parser.error`, exit 2) but `atomic_write_json(args.output,
  report)` sat outside the try with the same two shapes (audit
  L2). Both now catch `OSError` around the write and print a
  clean one-line refusal naming the output path, exit 1. Missing
  or garbage demo inputs are not affected — they still exit 0
  with an honest zero-signal `NOT_READY` report.
  Subprocess-level tests prove both shapes for both CLIs and
  guard the healthy outputs.

- Bundle B (backtest.py CLI argument validation):
  the `__main__` block passed parsed args straight through to
  `run_backtest` with no guard, so `--bars 5` / `--minconf 200` /
  `--risk -1` / `--balance 0` all exited 1 with a raw `ValueError`
  traceback from inside `run_backtest` (`_backtest_integer` /
  `_backtest_confidence` / `_runner_settings`; audit L3, all
  shapes live-reproduced). The validation messages themselves are
  good — they just need the clean-refusal delivery: the `__main__`
  block now catches `ValueError` and prints a one-line refusal
  (`backtest: <exc>`), exit 1, matching the one-line refusal
  style the other CLIs use. Exit 1 (not `parser.error` exit 2)
  because the refusal is a runtime validation failure, not an
  argparse usage error. Subprocess-level tests prove all four
  shapes and guard the healthy `--bars 200` run.

Honest gaps (unchanged): 47 Playwright suites never executed
(gated Chromium download); Windows/MT5 native acceptance
pending, incl. MetaTrader5 5.0.6231 first native run; ≥5-day
real-feed season pending; MT5 allowlist guard deeper evasion
unprobed, not clean; cursor/keyset pagination deferred,
narrowed to unwindowed paging only; doctor paging smoke check
deferred a twelfth time.

## v2.5.168

Bundles A→B from the v2.5.168 improvement audit, picked
("do it all"). The audit re-verified the v2.5.167 surface (Bundle
A research-CLI corrupt-input guidance holds on all shapes
re-probed live; Bundle B snapshot degraded-input guidance holds
on both shapes re-probed live) and probed fresh ground — server
GET/POST/CSV error paths on a corrupt DB (25 + 5 cases),
doctor on degraded DBs, digest and ledger_cli on degraded DBs,
snapshot restore/list edges, digest period edges, scanner with
no MT5, webhook dispatch on a corrupt history file — and found
0 High, 0 Medium, 2 Low and 15 Infos, both findings
live-reproduced. Two probe-pollution incidents are recorded
openly in the audit (§6): a live `scanner --webhook-test` probe
wrote one synthetic record to the real
`data/webhook_outcomes.jsonl`, and a digest probe briefly wrote
one gitignored digest HTML into the real `data/digests/`; both
were deleted in-cycle and doctor re-verified "no
webhook_outcomes.jsonl yet". The lesson is recorded in the audit
(I12/I13): never run a live webhook-test dispatch without first
moving the real history file aside — patching a constant is not
a redirect — and scratch CWD does not redirect repo-relative
data paths. Research-only safety boundary unchanged: execution
remains disabled everywhere; no execution path added; DB schema
stays v7; routes stay 36. Coverage thresholds remain provisional
and unchanged. The Playwright Chromium download was not
attempted; panel/chart rendering stays headless-unverified. The
MT5 allowlist guard's deeper evasion remains **unprobed, not
clean** (see "Honest gaps" below) — do not claim it clean. No
browser-edition bundle: v2.5.152 Bundle D stands and the Pages
staged set is still exactly six files. No dependency drift:
every pinned package and all six Actions are at their latest
releases.

- Bundle A (tick_replay output-write guidance):
  `tick_replay_cli.main()` caught `ValueError` + `OSError`
  around load/replay (v2.5.167) but the output write stayed
  outside the catch on purpose, so `--output` to an unwritable
  path — under an existing file (`FileExistsError` from
  `mkdir`), under `/proc` (`FileNotFoundError`), or a blocked
  atomic commit (`PermissionError`) — printed a raw traceback
  (audit L1, all shapes live-reproduced), exit 1, nothing
  written. `main()` now catches `OSError` around `mkdir` + the
  atomic write and prints a clean one-line refusal naming the
  output path, exit 1. The v2.5.167 deliberate-surfacing
  rationale is superseded: the refusal surfaces the failure
  just as honestly, and it is what the project's own standard
  now requires everywhere else. `test_v2536`'s blocked-commit
  expectation is updated alongside — it asserted `main()`
  *raises* `PermissionError`, which encoded the traceback
  behaviour; it now asserts exit 1 with a clean refusal and
  the old result file byte-identical. Subprocess-level tests
  prove both unwritable-output shapes and guard the healthy
  output.

- Bundle B (fib_fvg remaining traceback shapes):
  `fib_fvg_research_cli.main()` wrapped only `pd.read_csv`
  (v2.5.167 L2), so three further shapes escaped with a raw
  traceback (audit L2, all shapes live-reproduced), exit 1:
  duplicate / non-chronological timestamps (`ValueError` from
  `_validated_frame` via `backtest_fvg_timeframe`), one garbage
  timestamp string in the time column (`ValueError` from
  `pd.to_datetime`), and an unwritable `--output`
  (`FileExistsError` from `mkdir`). `main()` now catches
  `ValueError` around the `to_datetime` conversion and the
  backtest call (clean refusal naming the input file) and
  `OSError` around `mkdir` + `write_text` (clean refusal naming
  the output path), exit 1, nothing written. Subprocess-level
  tests prove all five shapes and guard the healthy research
  run.

Honest gaps (unchanged): 47 Playwright suites never executed
(gated Chromium download); Windows/MT5 native acceptance
pending, incl. MetaTrader5 5.0.6231 first native run; ≥5-day
real-feed season pending; MT5 allowlist guard deeper evasion
unprobed, not clean; cursor/keyset pagination deferred,
narrowed to unwindowed paging only; doctor paging smoke check
deferred an eleventh time.

## v2.5.167

Bundles A→B from the v2.5.167 improvement audit, picked
("do it all"). The audit re-verified the v2.5.166 surface (Bundle
A snapshot name + manifest filename validation holds on all
shapes re-probed live; Bundle B digest output write guidance
holds on both shapes re-probed live, and a healthy --output to
a fresh subdirectory still writes) and probed fresh ground —
server POST error paths (22 cases), webhook dispatch live
(refused / HTTP 500 / HTTP 200, history recorded), webhook URL
and event validation, scanner webhook flags, ledger_cli
remaining commands on a garbage DB, snapshot edges, digest
period edges — and found 0 High, 0 Medium, 4 Low and 11 Infos,
all four findings live-reproduced. One probe-pollution incident
is recorded openly in the audit (§6): a live `scanner
--webhook-test` probe wrote one synthetic record to the real
`data/webhook_outcomes.jsonl`; the file was deleted in-cycle
(copy kept in the audit scratch dir) and doctor re-verified
"no webhook_outcomes.jsonl yet". Research-only safety boundary
unchanged: execution remains disabled everywhere; no execution
path added; DB schema stays v7; routes stay 36. Coverage
thresholds remain provisional and unchanged. The Playwright
Chromium download was not attempted; panel/chart rendering
stays headless-unverified. The MT5 allowlist guard's deeper
evasion remains **unprobed, not clean** (see "Honest gaps"
below) — do not claim it clean. No browser-edition bundle:
v2.5.152 Bundle D stands and the Pages staged set is still
exactly six files. No dependency drift: every pinned package
and all six Actions are at their latest releases.

- Bundle A (research-CLI corrupt-input guidance):
  `tick_replay_cli.main()` had no error handling around
  `load_ticks` / `pd.Timestamp` / the replay call, so every
  corrupt-input shape — garbage bytes (`UnicodeDecodeError`
  from the `utf-8-sig` decode), wrong headers, wrong column
  count, non-numeric bid, missing file, bad
  `--entry-not-before` — printed a raw traceback (audit L1,
  all six shapes live-reproduced), failing closed with no
  output file written. `main()` now catches `ValueError` +
  `OSError` around the load/replay and prints a clean
  one-line refusal naming the input file, exit 1, nothing
  written; the output write stays outside the catch so a
  write failure still surfaces (test_v2536 asserts
  `PermissionError`). `fib_fvg_research_cli.main()` called
  `pd.read_csv` with no error handling, so garbage bytes and
  a missing file tracebacked (audit L2); it now catches
  `OSError` + `ValueError` around `read_csv` with the same
  clean refusal. Subprocess-level tests prove all eight
  shapes and guard the healthy replay, the healthy research
  run and the pre-existing missing-columns refusal.
  `tests/INDEX.md` gains the v2.5.167 section registering the
  new regression modules.

- Bundle B (snapshot_cli degraded-input guidance):
  `cmd_create` caught only `ValueError` around
  `snapshot_data_dir`, so a `--data-dir` pointing at a file
  raised a raw `NotADirectoryError` from the mkdir inside
  (audit L3, live-reproduced); `OSError` joins the catch
  with the same guided refusal, exit 1, no snapshot created,
  and the partial-dir cleanup is safe because `dest` was
  never created. `cmd_list` did `json.loads` +
  `manifest.get` with no guard, so one corrupt manifest —
  garbage JSON or a JSON list — failed the whole list with a
  raw traceback (audit L4, both shapes live-reproduced);
  an unparseable or non-dict manifest is now listed with
  unknown metadata (`created_utc` null, `files` [],
  `schema_version` null) and a non-dict `files` lists with
  unknown files, so one bad snapshot can no longer fail the
  list. Subprocess-level tests prove all shapes and guard
  the healthy create and list.

Honest gaps (unchanged): 47 Playwright suites never executed
(gated Chromium download); Windows/MT5 native acceptance
pending, incl. MetaTrader5 5.0.6231 first native run; ≥5-day
real-feed season pending for the provisional coverage
thresholds; MT5 guard deeper evasion unprobed, not clean;
cursor/keyset pagination still deferred, narrowed to
unwindowed paging only; doctor paging smoke check deferred a
tenth time.

## v2.5.166

Bundles A→B from the v2.5.166 improvement audit, picked
("do it all"). The audit re-verified the v2.5.165 surface (Bundle
A corrupt-input guidance holds on all four shapes re-probed live,
plus `ledger_cli open` on a garbage DB; Bundle B's
upload-pages-artifact v5.0.1 pin stands, all six Actions at
latest, exact pins) and probed fresh ground — doctor on a
partial-schema DB and on a future-schema DB, doctor with a file
as `--data-dir`, digest on an empty data dir, remaining
snapshot-restore shapes, server GET error paths (18 cases),
CLI argument edges, and the browser edition's vendored
Chart.js + security headers — and found 0 High, 0 Medium, 3 Low
and 10 Infos, all three findings live-reproduced. Research-only
safety boundary unchanged: execution remains disabled everywhere;
no execution path added; DB schema stays v7; routes stay 36.
Coverage thresholds remain provisional and unchanged. The
Playwright Chromium download was not attempted; panel/chart
rendering stays headless-unverified. The MT5 allowlist guard's
deeper evasion remains **unprobed, not clean** (see "Honest
gaps" below) — do not claim it clean. No browser-edition
bundle: v2.5.152 Bundle D stands and the Pages staged set is
still exactly six files. No dependency drift: every pinned
package and all six Actions are at their latest releases.

- Bundle A (snapshot name + manifest filename validation):
  `cmd_create` used `--name` as a raw path component, so
  "../evil-snap" landed in the data dir itself and an absolute
  name landed anywhere on disk — outside `snapshots/`,
  invisible to list/restore, so the operator believed they
  held a snapshot they could not restore (audit L1, all three
  shapes live-reproduced). `_verify_manifest` validated
  manifest shape (v2.5.165) but not filenames, so a
  hand-crafted "../../escape.txt" with a matching hash passed
  the hash check and restore failed at the staged temp write
  with a raw `FileNotFoundError` traceback — failing closed,
  so the defect was the traceback, not a write (audit L2).
  The fix: `_validate_snapshot_name` in `snapshot_cli.py`
  rejects separators, absolute paths and "." / ".." with the
  guided refusal; `_verify_manifest` in `data_snapshot.py`
  rejects any unsafe filename the same way, raising the
  library's `ValueError` which `cmd_restore` already guides.
  Subprocess-level tests prove all shapes (exit 1, no
  Traceback on stderr, nothing created or written outside
  `snapshots/`, live data byte-identical) and guard the healthy
  create and restore paths. `tests/INDEX.md` gains the
  v2.5.166 section registering the new regression modules.

- Bundle B (digest output write guidance): `digest_cli.main()`
  called `mkdir` / `write_text` with no error handling, so an
  unwritable `--output` path printed a raw traceback (audit
  L3, both shapes live-reproduced — a path under `/proc`, and
  a path under an existing file). `main()` now catches
  `OSError` around the mkdir/write and prints a clean
  one-line refusal naming the path, exit 1. Subprocess-level
  tests prove both shapes and guard the healthy `--output` to
  a fresh subdirectory.

Honest gaps (unchanged): 47 Playwright suites never executed
(gated Chromium download); Windows/MT5 native acceptance
pending, incl. MetaTrader5 5.0.6231 first native run; ≥5-day
real-feed season pending for the provisional coverage
thresholds; MT5 guard deeper evasion unprobed, not clean;
cursor/keyset pagination still deferred, narrowed to
unwindowed paging only; doctor paging smoke check deferred a
ninth time.

## v2.5.165

Bundles A→B from the v2.5.165 improvement audit, picked
("do it all"). The audit re-verified the v2.5.164 surface (the
webhook-history escape stays closed under a full baseline run —
no `webhook_outcomes.jsonl` in the real data dir afterwards;
CLI corrupt-input guidance holds on all four `ledger_cli`
commands; ruff 0.17.8) and probed fresh ground — doctor on a
v6-schema DB and on a garbage DB, server error paths, webhook
dispatch with undeliverable URLs, scanner flag validation,
`serve_browser.py` from the wrong directory, snapshot create
on a missing data dir — and found 0 High, 0 Medium, 1 Low and
10 Infos, the one finding live-reproduced. Research-only safety
boundary unchanged: execution remains disabled everywhere; no
execution path added; DB schema stays v7; routes stay 36.
Coverage thresholds remain provisional and unchanged. The
Playwright Chromium download was not attempted; panel/chart
rendering stays headless-unverified. The MT5 allowlist guard's
deeper evasion remains **unprobed, not clean** (see "Honest
gaps" below) — do not claim it clean. No browser-edition
bundle: v2.5.152 Bundle D stands and the Pages staged set is
still exactly six files. The GitHub Actions pins were
re-verified live again this cycle (five of six at their latest
releases, exact pins, not unpinned majors; the sixth is Bundle
B below).

- Bundle A (snapshot_cli corrupt-input guidance, all shapes):
  the v2.5.164 Bundle B fix caught only `ValueError` from
  `restore_data_dir` in `cmd_restore`, and three further
  corrupt-input shapes escaped it as raw tracebacks: (1)
  restore on a structurally malformed manifest (`"files"` a
  list) — `AttributeError` in `_verify_manifest`; (2) restore
  on a snapshot whose DB copy is corrupt but whose manifest
  hash was updated to match — `sqlite3.DatabaseError` in
  `_db_schema_version`; (3) create on a data dir with a
  corrupt `scanner.db` — `DatabaseError` in `_backup_db`,
  leaving a partial snapshot dir. All three were
  live-reproduced and all fail closed (exit 1, live data
  untouched), which is why this is a Low. The fix:
  `_verify_manifest` validates manifest shape and raises
  `ValueError` for any malformed manifest; `_db_schema_version`
  and `_backup_db` convert `DatabaseError` into the library's
  `ValueError` refusal; `cmd_create` prints a one-line refusal
  and removes the partial snapshot dir on failure (only files
  this create wrote — a pre-existing dir or its files are
  never removed); `cmd_list` reports an unknown schema
  version instead of tracebacking on a corrupt snapshot
  database. Subprocess-level tests prove all three shapes
  (exit 1, no Traceback on stderr, live data byte-identical,
  no snapshot dir left behind on shape 3) and guard the
  healthy create path and the list path. `tests/INDEX.md`
  gains the v2.5.165 section registering the new regression
  module.

- Bundle B (upload-pages-artifact v5.0.0 → v5.0.1): the only
  Actions drift in the series. v5.0.1 is a macOS
  artifact-comparison test fix plus internal dependency
  bumps — no functional change for the Linux Pages deploy.
  One-line pin in `.github/workflows/pages.yml`, verified by
  the fresh Pages run the push triggers. This is the second
  pinned-dependency drift in the series (ruff 0.17.8 was the
  first, v2.5.164 Bundle C).

Honest gaps (unchanged): 47 Playwright suites never executed
(gated Chromium download); Windows/MT5 native acceptance
pending, incl. MetaTrader5 5.0.6231 first native run; ≥5-day
real-feed season pending; MT5 guard deeper evasion unprobed.
Cursor/keyset pagination remains the deferred M-priced
redesign: the repeat survives only unwindowed, where panels
replace (not accumulate) each page, so it shows as one visible
duplicated row at a page boundary and nothing is ever skipped;
windowed paging never repeats or skips.

## v2.5.164

Bundles A→B→C from the v2.5.164 improvement audit, picked
("do it all"). The audit re-verified the v2.5.163 surface (test
suite stops polluting the real webhook history) and probed fresh
ground — the v2.5.163 fix under a full baseline run, scanner
without MT5, backtest engine edge cases, snapshot / ledger /
digest / doctor CLI surfaces, env-var and server guards — and
found 0 High, 0 Medium, 2 Low and 10 Infos, both findings
live-reproduced. Research-only safety boundary unchanged:
execution remains disabled everywhere; no execution path added;
DB schema stays v7; routes stay 36. Coverage thresholds remain
provisional and unchanged. The Playwright Chromium download was
not attempted; panel/chart rendering stays headless-unverified.
The MT5 allowlist guard's deeper evasion remains **unprobed, not
clean** (see "Honest gaps" below) — do not claim it clean. No
browser-edition bundle: v2.5.152 Bundle D stands and the Pages
staged set is still exactly six files. The GitHub Actions pins
were re-verified live again this cycle (all six at their latest
releases, exact pins, not unpinned majors). The v2.5.163 fix
itself leaked under a full run — see Bundle A.

- Bundle A (close the webhook-history escape): the v2.5.163
  quiet-wait leaked — a delivery to a hanging endpoint times
  out after 5s, outlives the 0.3s quiet window, and records
  into the real file once the patch lifts (live-reproduced: one
  synthetic `cycle_recovered` / failed / TimeoutError record
  appeared in the tree's real `data/webhook_outcomes.jsonl`
  during a full baseline run, a file that did not exist before
  the run). The six dispatch-path modules now join every live
  `webhook-alert` delivery thread in `tearDownModule` (shared
  8s deadline, comfortably past the 5s delivery timeout)
  before lifting the `DATA_DIR` patch, and
  `test_v25151_bundle_b.py` carries the same join as a safety
  net. The regression test proves the hang shape too: notify
  to a hanging receiver, close only after the delivery thread
  has connected, join the thread, lift the patch, and assert
  the record lands in the temp history while the real file is
  byte-identical; source pins assert every module joins the
  delivery threads. No route, panel, digest or doctor
  behaviour changes — test-only fix.

- Bundle B (CLI corrupt-input guidance): `ledger_cli` and
  `snapshot_cli restore` surfaced a raw traceback on corrupt
  input instead of the v2.5.141 recovery-guidance standard
  (already used by `scanner.py` and `server.py`). `ledger_cli`
  now catches `sqlite3.DatabaseError` around `TradeLedger`
  construction and the four commands and prints the shared
  recovery guidance (exit 1, file untouched); `snapshot_cli
  restore` catches `ValueError` from `restore_data_dir`
  (manifest / schema / hash refusals) and prints a one-line
  refusal plus the recovery pointer (exit 1, live data
  untouched). The library keeps raising `ValueError`, as its
  docstring promises. Subprocess-level tests prove both
  surfaces and guard the honest-empty summary on a missing DB
  and the clean missing-snapshot refusal.

- Bundle C (tooling currency: ruff 0.17.7 → 0.17.8): the
  first pinned-dependency drift in the series, verified clean
  on both trees with 0.17.8 before the bump. Pin in
  `requirements-dev.txt`, both pin-enforcement tests, and the
  local venv; CI installs ruff from `requirements-dev.txt`,
  so no workflow change is needed.

Honest gaps (unchanged): 47 Playwright suites never executed
(gated Chromium download); Windows/MT5 native acceptance
pending, incl. MetaTrader5 5.0.6231 first native run; ≥5-day
real-feed season pending; MT5 guard deeper evasion unprobed.
Cursor/keyset pagination remains the deferred M-priced
redesign: the repeat survives only unwindowed, where panels
replace (not accumulate) each page, so it shows as one visible
duplicated row at a page boundary and nothing is ever skipped;
windowed paging never repeats or skips.

## v2.5.163

Bundle A from the v2.5.163 improvement audit, picked
("do it all"). The audit re-verified the v2.5.161 surface
(CSV download carries the window pin) and probed fresh ground
— doctor and digest under degraded data, webhook history
validation, route parameter discipline, the browser edition —
and found 0 High, 0 Medium, 1 Low and 9 Infos, the finding
live-reproduced in the test suite's own writes. Research-only
safety boundary unchanged: execution remains disabled
everywhere; no execution path added; DB schema stays v7;
routes stay 36. Coverage thresholds remain provisional and
unchanged. The Playwright Chromium download was not attempted;
panel/chart rendering stays headless-unverified. The MT5
allowlist guard's deeper evasion remains **unprobed, not
clean** (see "Honest gaps" below) — do not claim it clean. No
browser-edition bundle: v2.5.152 Bundle D stands and the Pages
staged set is still exactly six files. The GitHub Actions pins
were re-verified live again this cycle (all six at their latest
releases, exact pins, not unpinned majors). The v2.5.162 study
shipped nothing (convergence confirmed with evidence).

- Bundle A (test suite stops polluting the real webhook
  history): the dispatch path records every outcome in the
  history JSONL under `webhook_alerts.DATA_DIR`, which defaults
  to the tree's real `data/` dir. The history test classes
  patch `DATA_DIR` to a temp dir, but the dispatch-path test
  classes did not: a suite run wrote ~50 synthetic records
  (closed-port and local-receiver deliveries) into the real
  `data/webhook_outcomes.jsonl` and once fired the 512 KiB
  prune, which kept the newest 1,000 records and dropped
  ~1,900 — including whatever genuine operator history had
  accumulated (live-reproduced: 2,899 records at study start,
  1,049 after one baseline run). The six dispatch-path modules
  now patch `DATA_DIR` to a temp dir for the whole module and
  wait for the temp history to go quiet before lifting the
  patch, because `notify_*` dispatches on a daemon thread and a
  hanging endpoint can still be inside its 5s timeout when the
  last test returns. A new regression test proves dispatch with
  `DATA_DIR` patched leaves the real history byte-identical and
  pins the patch in every dispatch-path module. The polluted
  tree file was deleted (gitignored, regenerates on first
  dispatch) so doctor/digest start from the honest empty state.
  No route, panel, digest or doctor behaviour changes —
  test-only fix.

Honest gaps (unchanged): 47 Playwright suites never executed
(gated Chromium download); Windows/MT5 native acceptance
pending, incl. MetaTrader5 5.0.6231 first native run; ≥5-day
real-feed season pending; MT5 guard deeper evasion unprobed.
Cursor/keyset pagination remains the deferred M-priced
redesign: the repeat survives only unwindowed, where panels
replace (not accumulate) each page, so it shows as one visible
duplicated row at a page boundary and nothing is ever skipped;
windowed paging never repeats or skips.

## v2.5.161

Bundle A from the v2.5.161 improvement audit, picked
("do it all"). The audit re-verified the v2.5.160 surface
(window-bound pin for paged reads) and found 0 High, 0 Medium,
1 Low and 8 Infos, the finding live-reproduced in the pin's new
ground. Research-only safety boundary unchanged: execution
remains disabled everywhere; no execution path added; DB schema
stays v7; routes stay 36. Coverage thresholds remain provisional
and unchanged. The Playwright Chromium download was not
attempted; panel/chart rendering stays headless-unverified. The
MT5 allowlist guard's deeper evasion remains **unprobed, not
clean** (see "Honest gaps" below) — do not claim it clean. No
browser-edition bundle: v2.5.152 Bundle D stands and the Pages
staged set is still exactly six files. The GitHub Actions pins
were re-verified live again this cycle (all six at their latest
releases, exact pins, not unpinned majors).

- Bundle A (CSV download carries the pin): both panels' CSV
  download URL builders took only (state|event, window), never
  the active pin, so a download re-resolved the window from the
  request clock at download time (live-reproduced: a pinned
  view total 6 at t1, a CSV downloaded 8s later with 5 rows,
  the boundary record absent). The builders now take the
  active pin (same guard as the page-fetch builders: window
  set and a parseable stamp — the route 400s a pin without a
  window), and both panels re-point the download link once the
  pin is known from the first-page response, so the file covers
  the same pinned window as the rows on screen. No route
  change — the routes already honoured ?since_utc= on CSV. The
  JSON "truncated" field is tail-scoped, not page-scoped, and
  is unchanged; the offset-0 download (a download is the first
  page of the selection) stays deliberate.

Honest gaps (unchanged): 47 Playwright suites never executed
(gated Chromium download); Windows/MT5 native acceptance
pending, incl. MetaTrader5 5.0.6231 first native run; ≥5-day
real-feed season pending; MT5 guard deeper evasion unprobed.
The window-bound pin now reaches the CSV downloads too
(Bundle A above). Offset paging on live append-only data can
still repeat a row when a new record lands between page
fetches — inherent to offset paging, recorded in the audit,
not a window-bound defect; cursor/keyset pagination remains
the deferred M-priced redesign. Windowed paging never repeats
or skips: the pinned until excludes records that land after
the first page.

## v2.5.160

Bundle A from the v2.5.160 improvement audit, picked
("do it all"). The audit re-verified the v2.5.159 surface
(journal panel paging honesty, CSV truncated honesty) and found
0 High, 0 Medium, 1 Low and 9 Infos, the finding live-reproduced
in the paging surface. Research-only safety boundary
unchanged: execution remains disabled everywhere; no execution
path added; DB schema stays v7; routes stay 36. Coverage
thresholds remain provisional and unchanged. The Playwright
Chromium download was not attempted; panel/chart rendering
stays headless-unverified. The MT5 allowlist guard's deeper
evasion remains **unprobed, not clean** (see "Honest gaps"
below) — do not claim it clean. No browser-edition bundle:
v2.5.152 Bundle D stands and the Pages staged set is still
exactly six files. The GitHub Actions pins were re-verified
live this cycle (all six at their latest releases) — correcting
the record: the workflows carry exact pins, not unpinned
majors as the v2.5.158/159 audits said.

- Bundle A (window-bound pin for paged reads): both routes
  resolved the window from the request clock, so a record
  within the inter-fetch gap of the window boundary aged out
  between page fetches (live-reproduced: one outcome record
  3s inside the 24h boundary, ?window=24h total 6 at t1, 5
  after an 8s sleep; the unwindowed control stayed at 6).
  The routes now accept the first page's echoed since_utc as
  the window bound (strict ISO-8601 parse, at-most-once, 400
  on bad, and it requires ?window=), and the panels pass it
  back on later page fetches. The upper bound is pinned the
  same way — until = pinned since + the fixed window — so
  every page judges against one fixed interval. The JSON
  "truncated" field is tail-scoped, not page-scoped, and is
  unchanged.

Honest gaps (unchanged): 47 Playwright suites never executed
(gated Chromium download); Windows/MT5 native acceptance
pending, incl. MetaTrader5 5.0.6231 first native run; ≥5-day
real-feed season pending; MT5 guard deeper evasion unprobed.
The window-bound pin is now shipped (Bundle A above). Offset
paging on live append-only data can still repeat a row when a
new record lands between page fetches — inherent to offset
paging, recorded in the audit, not a window-bound defect;
cursor/keyset pagination remains the deferred M-priced
redesign.

## v2.5.159

Bundles A→B from the v2.5.159 improvement audit, picked
together ("do it all"). The audit re-verified the v2.5.158 surface
(outcomes paging, journal paging, README counts fix) and found
0 High, 0 Medium, 2 Lows and 7 Infos, both findings live-reproduced
in the new paging surface. Research-only safety boundary
unchanged: execution remains disabled everywhere; no execution
path added; DB schema stays v7; routes stay 36. Coverage
thresholds remain provisional and unchanged. The Playwright
Chromium download was not attempted; panel/chart rendering
stays headless-unverified. The MT5 allowlist guard's deeper
evasion remains **unprobed, not clean** (see "Honest gaps"
below) — do not claim it clean. No browser-edition bundle:
v2.5.152 Bundle D stands and the Pages staged set is still
exactly six files, so there is no Bundle C in v2.5.159.

- Bundle A (journal panel paging honesty): the first "Load
  older cycles" click expands at offset 0 — the 500-row page
  is a superset of the 20-row preview, mirroring the outcomes
  panel — instead of fetching offset 20 and dropping rows
  1–20 while the summary still called row 21 the latest cycle
  (live-reproduced: the summary flipped to a 2h-old staged
  cycle while the true latest, Committed 5s ago, was hidden).
  The summary claims "Latest cycle" only when the served page
  starts at offset 0 and says "First row on this page" past
  it; the recovery caption is plain on the first page and
  explicitly page-scoped past it.
- Bundle B (CSV truncated honesty): both CSV builders and
  both CSV routes compute truncated as offset + rows < total,
  so the last page and an empty out-of-range page no longer
  claim a rest that does not exist (header "false", no
  "# truncated:" marker, no "; page with ?offset= for the
  rest" suffix). An empty out-of-range page keeps a disclosure
  line ("# showing no rows (offset N) of M …") that promises
  no rest. The JSON "truncated" field on the outcomes payload
  is tail-scoped, not page-scoped, and is unchanged.

Honest gaps (unchanged): 47 Playwright suites never executed
(gated Chromium download); Windows/MT5 native acceptance
pending, incl. MetaTrader5 5.0.6231 first native run; ≥5-day
real-feed season pending; MT5 guard deeper evasion unprobed.
Journal panel paging honesty and CSV truncated honesty are
now shipped (Bundles A and B above).

## v2.5.158

Bundles A→B from the v2.5.158 improvement audit, picked
together ("do it all"). The audit re-verified the v2.5.157 surface
(trends parity, journal CSV attribution, CI annotation hygiene)
and found 0 High, 0 Medium, 2 Lows and 5 Infos. Research-only safety boundary
unchanged: execution remains disabled everywhere; no execution
path added; DB schema stays v7; routes stay 36. Coverage
thresholds remain provisional and unchanged. The Playwright
Chromium download was not attempted; panel/chart rendering
stays headless-unverified. The MT5 allowlist guard's deeper
evasion remains **unprobed, not clean** (see "Honest gaps"
below) — do not claim it clean. No browser-edition bundle:
v2.5.152 Bundle D stands and the Pages staged set is still
exactly six files, so there is no Bundle C in v2.5.158.

- Bundle A (outcomes paging): GET `/api/webhook/outcomes`
  takes `?offset=` with the same strict-ASCII-digits,
  at-most-once discipline as `?limit=` (empty, repeated or
  non-integer is a 400; 0 is a valid offset, the first page).
  `read_history()` already materialises the whole bounded
  tail, so the offset is a slice of a list already held, not
  a tail-read redesign: the payload echoes "offset", "total"
  stays the matching-in-tail count and "count" the page size,
  and an out-of-range offset returns an empty page with the
  honest total, never a 400. The CSV form takes the same
  offset (X-Outcomes-Offset header) and its truncation marker
  names the slice when offset is set ("showing rows 101–200
  of 950…"), never a bare "showing 100 of 950" on page 2.
  The panel "Load older outcomes" pager offers the next page
  while offset + count < total. Pages beyond the bounded tail
  are genuinely unavailable — total is tail-scoped and
  truncated already discloses it.
- Bundle B (journal paging): GET `/api/system/cycles` takes
  `?offset=` (JSON + CSV) with the same discipline.
  `recent_cycles_with_summary()` is `OFFSET ?` on the same
  query (a slice of the Python-filtered list on the windowed
  path); newest-first order is preserved across pages with no
  row repeated or skipped, "total" and "by_state" stay
  unpaged, and an out-of-range offset returns an empty page
  with the honest total, never a 400. The CSV form takes the
  same offset (X-Journal-Offset header) and its truncation
  marker names the slice ("showing rows 501–1000 of 1500…").
  The panel "Load older cycles" pager offers the next page
  while offset + shown < total, and the summary line names
  the slice it shows.

Honest gaps (unchanged): 47 Playwright suites never executed
(gated Chromium download); Windows/MT5 native acceptance
pending, incl. MetaTrader5 5.0.6231 first native run; ≥5-day
real-feed season pending; MT5 guard deeper evasion unprobed.
Outcomes pagination past 100 and journal paging past 500 are
now shipped (Bundles A and B above).

## v2.5.157

Bundles A→B→C from the v2.5.157 improvement audit, picked
together ("do it all"). The audit re-verified the v2.5.156 surface
(pages.yml build/deploy split, Actions at Node 24 majors,
outcomes CSV attribution, doctor trends split) and found 0 High,
0 Medium, 3 Lows and 5 Infos. Research-only safety boundary
unchanged: execution remains disabled everywhere; no execution
path added; DB schema stays v7; routes stay 36. Coverage
thresholds remain provisional and unchanged. The Playwright
Chromium download was not attempted; panel/chart rendering
stays headless-unverified. The MT5 allowlist guard's deeper
evasion remains **unprobed, not clean** (see "Honest gaps"
below) — do not claim it clean. No browser-edition bundle:
v2.5.152 Bundle D stands and the Pages staged set is still
exactly six files, so there is no Bundle D in v2.5.157.

- Bundle A (trends parity): the panel trend line renders the
  per-window ready/withheld split from the same by-state bucket
  the digest and the doctor already render, so the panel is no
  longer the odd one out of the three surfaces; a malformed
  bucket renders no line, as before. The aggregation reports
  `streak_broken_by_unknown` — True only when the newest row
  the streak walk sees is in an unrecognised state, never
  folded into `excluded` — and the panel, digest and doctor
  disclose it instead of a bare "No current run."; the foreign
  state is named, never echoed.
- Bundle B (journal CSV attribution): GET
  `/api/system/cycles?format=csv` sets `X-Journal-State`,
  `X-Journal-Window` and `X-Journal-Since` (null filters
  echoed as absent headers, never invented; Since follows
  Window) and the truncation marker names the active filters
  ("... matching cycles for state committed in the last 7 days
  ...", omitting absent filters), so a saved file records the
  selection that produced it. The mirror of v2.5.156 Bundle B
  for the outcomes CSV; the outcomes CSV and the journal JSON
  form are untouched.
- Bundle C (CI annotation hygiene): the three account-switch
  abort tests capture stderr around the deliberate aborts and
  assert the traceback lands in the buffer, so the expected
  tracebacks stop surfacing as CI error annotations. No
  production change: the generic handlers' `log.error` +
  `traceback.print_exc()` stay as the operator diagnostic for
  a real mid-scan account switch.

Honest gaps (unchanged): 47 Playwright suites never executed
(gated Chromium download); Windows/MT5 native acceptance
pending, incl. MetaTrader5 5.0.6231 first native run; ≥5-day
real-feed season pending; MT5 guard deeper evasion unprobed.
Outcomes pagination past 100 remains deferred.

## v2.5.156

Bundles A→B→C from the v2.5.156 improvement audit, picked
together ("do it all"). The audit re-verified the v2.5.155 surface
(trends on demand + 30s cache, outcome `?window=` + show-more,
doctor trends check + digest window split) and found 2 Mediums
and 2 Lows and no High. Research-only safety boundary
unchanged: execution remains disabled everywhere; no execution
path added; DB schema stays v7; routes stay 36. Coverage
thresholds remain provisional and unchanged. The Playwright
Chromium download was not attempted; panel/chart rendering
stays headless-unverified. The MT5 allowlist guard's deeper
evasion remains **unprobed, not clean** (see "Honest gaps"
below) — do not claim it clean. No browser-edition bundle:
v2.5.152 Bundle D stands and the Pages staged set is still
exactly six files, so there is no Bundle D in v2.5.156.

- Bundle A (deployment hygiene): `pages.yml` is split into a
  build job (checkout, stage, configure-pages,
  upload-pages-artifact) and a deploy job (needs: build,
  deploy-pages only, no upload step) — the old single deploy
  job both uploaded and deployed, so any re-run of a failed
  deploy re-uploaded the artifact and died with "Multiple
  artifacts", exactly what poisoned Pages runs #4 (v2.5.153)
  and #6 (v2.5.155); with the split a failed deploy is safely
  re-runnable. The allowlist staging is byte-identical, the
  paths trigger, workflow_dispatch, top-level `contents: read`
  only, the main-only guard on the deploy job, and the
  environment are unchanged; the guard test pins the split
  and checks the workflow parses as YAML. All six GitHub
  Actions move to the Node 24-era majors (checkout v7.0.1,
  setup-python v7.1.0, setup-node v7.2.0, configure-pages
  v6.0.0, upload-pages-artifact v5.0.0, deploy-pages v5.0.1)
  in both workflows as applicable, and `node-version` goes
  20 → 24 in `ci.yml`. The repo keeps its unpinned-majors
  convention — no switch to SHA pinning. CI itself is the
  verification: the Node 20 deprecation warnings must be gone
  from the new runs.
- Bundle B (outcomes CSV attribution): GET
  `/api/webhook/outcomes?format=csv` sets `X-Outcomes-Event`,
  `X-Outcomes-Window` and `X-Outcomes-Since` (null filters
  echoed as absent headers, never invented; Since follows
  Window) and the truncation marker names the active filters
  ("... matching outcomes for event X in the last 24 hours
  ...", omitting absent filters), so a saved file records the
  selection that produced it. The journal CSV is untouched.
- Bundle C (doctor trends split): the doctor's journal-trends
  line renders the per-window ready/withheld split from the
  same by-state bucket the digest renders (the same
  `_window_split` logic, kept as a local copy so `doctor_cli`
  stays standalone; 'other' states named per window, never
  echoed), keeping totals/prior/run/age/excluded wording and
  the WARN/PASS posture unchanged. A malformed by-state bucket
  renders the line unavailable, never a zero split.

Honest gaps (unchanged): 47 Playwright suites never executed
(gated Chromium download); Windows/MT5 native acceptance
pending, incl. MetaTrader5 5.0.6231 first native run; ≥5-day
real-feed season pending; MT5 guard deeper evasion unprobed.
The live demo serves v2.5.154 until this cycle's fresh Pages
run deploys (runs #4 and #6 are poisoned; never re-run a Pages
deploy job in this repo).

## v2.5.155

Bundles A→B→C from the v2.5.155 improvement audit, picked
together ("do it all"). The audit re-verified the v2.5.154 surface
(outcome-history `?event=` filter + `?format=csv`, streak 30d
bound + `streak_newest_age_seconds`, trends SQL prefilter,
digest trends section + zero-filled by-event, panel event
chips) and found 1 Medium and 2 Lows and no High.
Research-only safety boundary unchanged: execution remains
disabled everywhere; no execution path added; DB schema stays
v7; routes stay 36. Coverage thresholds remain provisional and
unchanged. The Playwright Chromium download was not attempted;
panel/chart rendering stays headless-unverified. The MT5
allowlist guard's deeper evasion remains **unprobed, not
clean** (see "Honest gaps" below) — do not claim it clean. No
browser-edition bundle: v2.5.152 Bundle D stands and the Pages
staged set is still exactly six files, so there is no Bundle D
in v2.5.155.

- Bundle A (honesty + cost): the cycles route computes
  `summary.trends` only when asked (`?trends=1`;
  empty/repeated/unknown is a 400, JSON-only) and caches the
  computed payload server-side for one poll interval (30s), so
  the default poll executes no trends query at all (audit M1 —
  the SQL prefilter still full-scans in SQLite because
  `julianday()` defeats any plain index; the saving is demand
  + cache, not an index, and no schema change was made). The
  panel asks on a slower cadence (every 4th 30s refresh) and
  keeps the last fetched aggregate for up to 5 minutes. The
  flaky arrival-order assertion (audit L1) now asserts the
  multiset; the excluded-row wording names its bounded-read
  scope ("within the served windows") in the panel and the
  digest (audit L2); a run with no streak age renders no line
  in the panel and "unavailable" in the digest, never "Current
  run" (audit I2); the streak walk is time-ordered
  (`started_utc` DESC, rowid DESC tiebreak) instead of
  rowid-ordered (audit I3).
- Bundle B (outcome-history window filter + show-more): GET
  `/api/webhook/outcomes` gains `?window=` (24h/7d/30d, the
  journal's window discipline: a look-back from the reader's
  clock, inclusive below and at now above, so a record exactly
  at the bound is in and a future-dated record belongs to no
  past window; empty, repeated or unknown is a 400, the same
  discipline as `?event=`). Window and event combine, limit
  applies after both filters, and the payload echoes the
  window as `window` plus the exact bound it resolved to as
  `since_utc` (both null when unwindowed); total/count
  describe the windowed matching records in the bounded tail
  read only, with `truncated` still disclosing the cap. The
  CSV form takes the same window, so its headers and
  truncation marker describe the same windowed matching set.
  The dashboard panel gains time-window chips (persisted,
  validated, like the event chips) and a "show more" button
  that fetches limit=100 on demand — bounded at the route's
  100-row cap, no pagination past it — and the CSV download
  link mirrors the window and event selection.
- Bundle C (digest/doctor parity): the doctor prints a
  journal-trends line — per-window totals and the
  ready/withheld run from the same `journal_trends()`
  aggregation the panel and digest use, with the stale-run
  wording ("Latest run", WARN) and the excluded-row
  disclosure; the doctor is a one-shot CLI, so computing
  trends there pays no per-poll cost and leaves the server's
  on-demand/cached discipline untouched. The digest shows the
  ready/withheld split per window from the same by-state
  bucket (a malformed bucket renders the section unavailable;
  an unrecognised state is stated per window, never echoed).
  Doctor checks go 17 -> 18.

Honest gaps (unchanged): 47 Playwright suites never executed
(gated Chromium download); Windows/MT5 native acceptance
pending, incl. MetaTrader5 5.0.6231 first native run; ≥5-day
real-feed season pending; MT5 guard deeper evasion unprobed.

## v2.5.154

Bundles A→B→C from the v2.5.154 improvement audit, picked
together ("do it all"). The audit re-verified the v2.5.153 surface
(outcome-history read API, journal trends/streaks, opt-in cycle
retention, doctor by_event parity, tail-cut fix, cache narrowing)
and found 2 Lows and no High/Medium. Research-only safety
boundary unchanged: execution remains disabled everywhere; no
execution path added; DB schema stays v7; routes stay 36. Coverage
thresholds remain provisional and unchanged. The Playwright
Chromium download was not attempted; panel/chart rendering stays
headless-unverified. The MT5 allowlist guard's deeper evasion
remains **unprobed, not clean** (see "Honest gaps" below) —
do not claim it clean. No browser-edition bundle: v2.5.152
Bundle D stands and the Pages staged set is still exactly six
files, so there is no Bundle D in v2.5.154.

- Bundle A (trends honesty + cost): the streak walk in
  `journal_trends()` is bounded to the longest served window
  (30 days) — a journal whose newest cycle is 100 days old
  reports no streak, and a run reaching back past 30 days is
  capped there (audit L1); the payload carries
  `streak_newest_age_seconds` and the panel says "Latest run"
  with its age for a run whose newest cycle is over a day old
  instead of calling a stale run current. The trends read is
  SQL-prefiltered to 2x the longest window (audit L2) instead
  of a full-table scan on every cycles-route poll; `excluded`
  now counts only the future-dated rows the bounded read sees.
- Bundle B (outcome-history filter + CSV export): GET
  `/api/webhook/outcomes` gains `?event=` (one event from the
  shared vocabulary; empty, repeated or unknown is a 400) and
  `?format=csv` following the journal CSV pattern exactly
  (formula-injection escaping, truncation stated in
  X-Outcomes-* headers and a trailing marker row; an unreadable
  history is a 503 for the CSV form). The payload echoes the
  filter as `event` and total/count describe the matching
  records only. The dashboard "recent outcomes" list gains
  event filter chips (persisted, vocabulary-validated) and a
  CSV download link mirroring the selection; a list whose
  event echo mismatches the filter asked for renders as
  unavailable, never partial.
- Bundle C (digest parity): the digest gains a trends/streak
  section from the same `journal_trends()` aggregation the
  panel renders, with the same excluded-row disclosure, and
  its by-event breakdown is zero-filled over the shared event
  vocabulary, as the doctor does (audit I1).

Honest gaps (unchanged): 47 Playwright suites never executed
(gated Chromium download); Windows/MT5 native acceptance
pending, incl. MetaTrader5 5.0.6231 first native run; ≥5-day
real-feed season pending; MT5 guard deeper evasion unprobed.

## v2.5.153

Bundles A→B→C from the v2.5.153 improvement audit, picked
together ("do it all"). The audit covered the v2.5.152 surface
adversarially (outcome visibility, journal insights + doctor
journal check, B-I3 fix, hardening, browser polish), freshness,
and feature candidates verified in source. Research-only safety
boundary unchanged: execution remains disabled everywhere; no
execution path added; DB schema stays v7. Coverage thresholds
remain provisional and unchanged. The Playwright Chromium
download was not attempted; panel/chart rendering stays
headless-unverified. The MT5 allowlist guard's deeper evasion
remains **unprobed, not clean** (see "Honest gaps" below) —
do not claim it clean. No browser-edition bundle: v2.5.152
Bundle D stands and the Pages staged set is still exactly six
files, so there is no Bundle D in v2.5.153.

- Bundle A (hardening sweep + doctor by_event parity): the
  bounded outcome-history tail read keeps a boundary-aligned
  first line and discards only a genuinely partial one (the
  v2.5.152 cut silently dropped one valid record); the
  outcome-summary cache key gains device+inode, so a history
  file replaced at the same mtime+size invalidates (the residual
  in-place forged-mtime hole is TTL-bounded and documented);
  the doctor webhook-history line gains the zero-filled
  by-event breakdown over the shared event vocabulary, matching
  the dashboard summary and the digest (audit F1); the
  recover_cycles lease path was re-read and no defect was
  found — a live peer's fresh heartbeat is never reaped, the
  future-heartbeat cap is mirrored in both stores, and the reap
  count is the UPDATE's rowcount.
- Bundle B (outcome-history read API + panel list): bounded
  GET `/api/webhook/outcomes` reuses `read_history` (same
  whitelist/caps, host-only, limit <= 100, newest-first,
  corrupt/truncated disclosed, failure-isolated); routes
  35 -> 36. The dashboard "recent outcomes" list renders it,
  scope-labelled scanner + web, newest first; a malformed
  payload or a single bad record makes the list unavailable,
  never partial; textContent only, never innerHTML.
- Bundle C (journal trends/streaks + cycle retention):
  `journal_trends()` gives per-window current-vs-prior
  by_state counts for every served window plus the current
  ready/withheld streaks, read-only over existing journal rows
  (unknown states count as other; future-dated and unparseable
  rows excluded and counted); the cycles route carries
  `summary.trends`, failure-isolated to null, and the panel
  renders it via `trendLine`. Bounded opt-in cycle retention
  in both journal stores (default 90 days, floored at the 30-day
  longest served window): only old terminal-state rows with a
  parseable start are deleted; a live staged annotation
  survives, as do future-dated and unparseable rows; the report
  states deleted/retained/skipped, requested and effective
  retention, and the cutoff. The doctor journal line gains the
  oldest cycle's age so a prune is observable, and
  `--prune-journal-days` is the explicit opt-in that runs the
  prune in both stores; the default doctor run deletes nothing.
  No digest change: the audit scopes none for C.

Honest gaps (unchanged): 47 Playwright suites never executed
(gated Chromium download); Windows/MT5 native acceptance
pending, incl. MetaTrader5 5.0.6231 first native run; ≥5-day
real-feed season pending; MT5 guard deeper evasion unprobed.

## v2.5.152

Bundles A→B→C→D from the v2.5.152 improvement audit, picked
together ("do it all"). The audit covered the v2.5.151 surface
adversarially (webhook outcome history, MT5 allowlist guard,
journal CSV), the open B-I3 journal-stamp item, freshness, and
feature candidates verified in source. Research-only safety
boundary unchanged: execution remains disabled everywhere; no
execution path added; no new routes (still 35); DB schema stays
v7. Coverage thresholds remain provisional and unchanged. The
Playwright Chromium download was not attempted; panel/chart
rendering stays headless-unverified.

- Bundle A (hardening + B-I3): per-process webhook-history prune
  temp (scanner/web collision closed, failed prune leaves none);
  error-length cap on write/read with doctor truncation and an
  honest docstring; bounded tail read with truncated flag;
  crash-torn last line terminated before append; MT5 allowlist
  guard recursive (`rglob`, tests/archive excluded) plus
  `getattr`-shape scan, mutation-proven; parse-correct
  upper-bounded [since, now] journal/digest windows (future,
  offset, garbage, and naive stamps excluded from windows, still
  shown unwindowed; summary bound normalised); future-heartbeat
  cap (>1 day = garbage, reapable) in both stores; panel
  future-dated wording.
- Bundle B (outcome visibility): recorded-outcome summary
  (total, by outcome/event/process, corrupt, truncated, latest
  host-only) in the existing `/api/system/status` route under
  `webhook.outcomes`, scope-labelled `scanner_and_web` against
  the configuration block's `web_process_environment`;
  single-entry mtime+size cache with short TTL against dashboard
  polling; failure isolation both ways; dashboard panel render
  with honest empty/unavailable states; digest by-event +
  latest-in-period + truncated parity with the doctor.
- Bundle C (journal insights + doctor journal check): cycles
  JSON `total` (both filters) + `summary.by_state` (window
  scope only, state filter ignored, scope labelled; unknown
  states count as other, never echoed/upgraded), panel summary
  line with honest zero counts, doctor journal check over both
  stores (17 checks: state counts, oldest staged age,
  future/unparseable start-stamp WARN; missing = fresh-install
  PASS creating nothing, corrupt/directory = WARN), digest
  unrecognised-state remainder.
- Bundle D (browser-edition polish): honest `<noscript>`
  message (demo needs JavaScript; research-only), meta
  description, and media-scoped light/dark theme-color pinned
  equal to the style.css `--bg` tokens, all inside the
  already-allowlisted index.html (Pages staged set still
  exactly six files, no inline script, meta-CSP unchanged).

## v2.5.151

Bundles A→B→C→D from the v2.5.151 improvement audit, picked
together ("do it all"). The audit covered only new ground — the
v2.5.150 surface adversarially (Pages demo, Chart.js 4.6.3,
journal window filter, doctor coverage line, webhook toggles +
`--webhook-test`), freshness, and deferred items re-priced.
Research-only safety boundary unchanged: execution remains
disabled everywhere; no execution path added; no new routes
(still 35); DB schema stays v7. Coverage thresholds remain
provisional and unchanged. The Playwright Chromium download was
not attempted; chart/panel rendering stays headless-unverified.

- Bundle A (hardening): all findings closed — B-L1 webhook
  307/308 redirect target revalidation (cross-host /
  https-to-http / credential-bearing refused, outcome log names
  the actual target host, same-host payload intact); B-L2 doctor
  read-only URI percent-quoting (`#`/`%`/space paths, no stray
  file, no false PASS); B-L3 closed-WAL doctor leaves no
  -shm/-wal and reads read-only directories (immutable when no
  live sidecar; live WAL still read through sidecars); doctor
  connect timeout on locked DB, NULL coverage extremes and
  huge-gap wording, directory-as-scanner.db no longer "no
  database yet"; explicit `--webhook-url` load-time validation
  + `--webhook-url ""` off switch overriding the env var;
  `notify_setup_admitted` never-raise parity; Pages guard
  pinning (exact top/job permissions, exact trigger paths,
  exact `_site` staging write shape — mutation-proven), browser
  referrer meta + `data:` favicon, browser README version
  guard. +29 tests.
- Bundle B (alert-history lite + toggle visibility):
  dispatch-time outcome JSONL (`data/webhook_outcomes.jsonl`;
  ts/event/outcome/host-only/error-or-reason/process, fixed
  field whitelist, secret-leak probes), failures recorded
  independent of the 300 s rate limiter, skipped/suppressed
  counted honestly, best-effort write never fails delivery,
  bounded prune (512 KiB trigger, newest 1,000, 90-day age,
  corrupt dropped), both processes record (server sites label
  `web`), doctor tail (missing/empty/corrupt honest,
  read-only), digest period counts, dashboard webhook block on
  the existing `/api/system/status` route with scope labelling
  (scanner flags separate, not shown; `setup_admitted`
  scanner-only). No schema bump. +23 Python, +7 Node tests.
- Bundle C (journal CSV export + docs parity): `?format=csv`
  on the existing `/api/system/cycles` (routes stay 35;
  `format=json`/absent is the unchanged JSON), same
  state/window/limit filters and 400 discipline for
  empty/repeated/unknown format/state/window/limit, states
  verbatim (never upgraded), quote/comma/newline/unicode
  escaping, formula-injection escaping, header row, `text/csv`
  + dated attachment filename, truncation stated in
  `X-Journal-*` headers and a trailing `# truncated:` marker
  row, panel Download CSV link carrying the current filter
  selection at the 500 cap, digest/journal window-vocabulary
  parity sentence in DOCS. +15 Python, +1 Node test.
- Bundle D (MetaTrader5 pin installability): pin 5.0.45 →
  5.0.6231, win32 marker kept. 5.0.45 ships only cp36–cp311
  win_amd64 wheels and no sdist, while setup has required
  64-bit Python 3.12 since v2.5.145 — so it could not be
  installed at all on a clean Windows Python 3.12 machine;
  5.0.6231 ships a cp312 wheel. Installability-driven only:
  the bumped pin is NOT yet accepted on Windows and the
  WINDOWS_MT5_SMOKE.md checklist remains the acceptance gate,
  unchanged. The used `mt5.*` surface was verified present in
  the 5.0.6231 cp312 wheel headless (constants in
  `MetaTrader5/__init__.py`; functions incl. `initialize`
  path/login kwargs in the `_core` extension) and is pinned to
  the exact read-only allowlist; no order/trade call anywhere
  in production. +6 tests.

## v2.5.150

Bundles A→B→C→D from the v2.5.150 improvement audit, picked
together ("do it all"). The audit covered only new ground — the
v2.5.149 surface adversarially, freshness, the two previously
gated items (Pages CORS, Chart.js), and deferred features
re-priced. Research-only safety boundary unchanged: execution
remains disabled everywhere; no execution path added; no new
routes (still 35); DB schema stays v7. Coverage thresholds remain
provisional and unchanged. The Playwright Chromium download was
not attempted; chart/panel rendering stays headless-unverified.

- Bundle A (hardening): all findings closed — M1 packaging walks
  exclude the full dirty-tree stray class (.env*, logs, db
  sidecars, *.sqlite*, case-insensitive variants, .git/, htmlcov/,
  symlinks) with the ~50-stray class planted in the guard; L1
  empty/repeated journal state/limit parameters are a 400; L2
  journal panel sequence-token race guard + persisted filter; L3
  coverage thresholds/observed render independently with honest
  "unavailable" wording; L4 _url_problem port/host validation
  shared by load/delivery/doctor, precedence caveat on every
  doctor line, zero secret leakage re-probed; L5 dead
  WRAPPER_EXCLUDE_DIRS deleted. +19 Python, +2 Node tests.
- Bundle B (Pages demo + Chart.js): pages.yml allowlist deploy of
  the browser edition (4 files + canonical chart.umd.js staged at
  the expected path + licence; main-only, least-privilege,
  meta-CSP = header CSP minus frame-ancestors), README live-demo
  link with indicative/no-scanner-logic note (CORS verified live:
  Access-Control-Allow-Origin: * for the Pages origin; one-time
  owner Pages-source setting still required). Chart.js vendored
  4.4.1 → 4.6.3, registry integrity verified, provenance in
  THIRD_PARTY_NOTICES/VENDOR.md, Node-load API-surface guard.
  +9 tests. Rendering unverified headless.
- Bundle C (journal + doctor parity): ?window=24h|7d|30d on the
  existing cycles route (empty/repeated/unknown is a 400, bound
  echoed as filter.since_utc, states never upgraded), panel window
  chips (aria-pressed, persisted, race-guarded); doctor coverage
  line (provisional thresholds single-sourced + observed extremes
  via the doctor's read-only URI, honest unavailable states).
  +17 Python, +3 Node tests.
- Bundle D (webhook operability): per-event toggles
  (--webhook-events / XAUUSD_ALERT_WEBHOOK_EVENTS, default all-on,
  invalid selection disables all and never echoes unknown tokens),
  gating inside notify_* covering all call sites; scanner
  --webhook-test labelled ping (exit 0/1/2, same
  URL/redirect/credential rules, not gated by toggles, no
  scanner/MT5 needed); INFO outcome log lines
  (outcome=delivered|skipped, rate-limited outcome=failed,
  host-only); doctor line reflects the selection. The v2.5.146
  no-toggles pin updated deliberately. +34 tests. Full alert
  history view stays deferred (L).

## v2.5.149

Bundles A→B→C from the v2.5.149 improvement audit, picked together
("do it all"). The audit covered only new ground — post-publish
state, the two bug classes CI's first run exposed (both verified
closed), dependency freshness, GitHub presentation, and a
verified-first feature pick list. Research-only safety boundary
unchanged: execution remains disabled everywhere; no execution
path added; no new routes (still 35); DB schema stays v7.
Coverage thresholds remain provisional and unchanged — this
release only makes them visible. The Playwright Chromium download
was not attempted; the Chart.js 4.6.3 swap and a GitHub Pages demo
remain gated on rendering/CORS verification respectively.

- Bundle A (packaging + refresh): the shipped/public v2.5.147 slim
  zip contained 8 stray working-tree files a clean build excludes
  (browser_edition/.ruff_cache x6, .coverage embedding local
  paths, a data/*.lock) — the browser packaging walk excluded only
  __pycache__ and the suffix exclusions missed .coverage/*.lock
  (audit P1). All walks now share the cache exclusions and exclude
  .coverage(+suffix) and *.lock/*.pyo; +4 tests plant the stray
  class in dirty fixture trees. pandas 3.1.1→3.1.2 and ruff
  0.17.6→0.17.7 patch bumps (pins + guard assertions in agreement,
  pip-audit clean); the stale "CI never run / no remote" ci.yml
  header comment corrected. The rebuilt release asset replaces
  the stray-carrying download.
- Bundle B (GitHub presentation): CI status badge, captioned
  synthetic-data browser-edition screenshot, and latest-release
  link on the repository front page (safety boundary and
  honest-gaps disclosure intact); SECURITY.md (private reporting,
  boundary restatement, never paste webhook URLs/MT5 logins,
  webhook handling rules accurate to the code), CONTRIBUTING.md
  with the boundary fence, bug-report issue template, and a
  prepared 1280x640 social-preview image (.github/social-preview.png)
  for the owner's Settings upload. +5 tests (skip cleanly from an
  extracted slim zip, where root community files do not ship).
- Bundle C (journal + honesty visibility): Scan journal panel
  state filter chips backed by validated/capped ?state=/?limit=
  parameters on the existing GET /api/system/cycles (unknown state
  or malformed limit is a 400, never a silently unfiltered read;
  filtering selects rows and never upgrades a cycle's state);
  provisional coverage thresholds (300 s / 2 samples, single-sourced
  in quote_coverage.thresholds()) printed in the research digest
  and on the dashboard coverage line, with observed gap/sample
  extremes (database.coverage_observed_stats) in the digest;
  doctor_cli webhook line validating $XAUUSD_ALERT_WEBHOOK_URL with
  the delivery path's _url_problem, host only, never the URL.
  +16 Python tests, +2 Node journal-panel tests.

## v2.5.147

The two actionable items from the v2.5.147 improvement audit,
picked together ("do it all"): the F1 recipe-sentence fix and
per-instance MT5 terminal selection — the feature the FE4
recipe's stopped sub-item made visible. Research-only safety
boundary unchanged: execution remains disabled everywhere; no
execution path added (terminal selection changes which terminal
the read-only feed attaches to, nothing else); no new routes
(still 35); DB schema stays v7. Coverage thresholds remain
provisional. Bundle U (user-gated verification) is not part of
this release: the Playwright Chromium download was not
attempted. Real MT5 terminal switching can only be exercised in
Bundle U on Windows; this release's tests run against the MT5
stub.

- Bundle A (recipe copy instruction, audit F1): the FE4
  recipe's "copy the whole project folder" was one level too
  small for a zip user — copying only the inner versioned
  folder leaves doctor_cli's docs check failing, because it
  resolves serve_browser.py via root.parent / "browser_edition",
  a sibling present only in the full extraction layout. The
  recipe now instructs copying the whole extracted package
  folder (the folder containing both the project folder and
  browser_edition\) and running SETUP / launch from the project
  folder inside each copy, and gains the audit's
  calendar-seeding clause (a fresh copy ships only
  news_calendar.example.csv). Docs-only — doctor's resolution
  logic is unchanged. +6 tests: the recipe wording is pinned
  against doctor's sibling resolution, exercised behaviourally
  (full package layout passes the docs check; an
  inner-folder-only copy fails it naming serve_browser.py).
- Bundle B (per-instance MT5 terminal selection): the codebase
  has exactly one mt5.initialize() call site — MT5Feed.connect()
  — so selection is plumbed through MT5Feed and every
  construction site (scanner, server scanner_loop, the server's
  legacy backtest worker, backtest.py) inherits identical
  behaviour; only the scanner gains a user-facing surface
  (--terminal / --login, mirrored as the mt5_terminal_path /
  mt5_login config keys), because per-instance selection is a
  scanner-instance concern and the web app is the
  single-instance dashboard host. With neither option set,
  connect() makes the bare mt5.initialize() of every prior
  release; otherwise only the provided arguments are passed
  (path= / login=). No password is accepted, stored or logged
  anywhere. --login is an assertion, not a switch: the chosen
  terminal must already hold a session for the account, and
  connect() verifies account_info().login at the account read
  it already performs — a mismatch fails the connect closed
  (one initialize attempt, a clear message with neither login
  value printed per the feed's account-privacy rule, terminal
  shut down, the existing reconnect backoff), and the scanner's
  start path turns a failed connect into a startup refusal, so
  no scan proceeds on the wrong account; a malformed account
  login fails closed the same way. CLI + config only, no
  environment-variable defaults — per-instance settings
  inherited from a shared environment are the recipe's
  documented webhook failure mode. The DOCS recipe's
  shared-terminal caveat is replaced by the real topology (one
  portable terminal copy per account; --terminal to choose,
  --login to prove). +16 tests. The v2.5.146 test that pinned
  the flags' ABSENCE is replaced by presence/plumbing pins —
  an expected replacement, recorded here and in the
  implementation report's assertion ledger.

## v2.5.146

Both remaining scoped feature items from the v2.5.142 audit's
feature list, picked together ("do it all"): the FE1 webhook
stretch events and FE4 Phase 0. Research-only safety boundary
unchanged: execution remains disabled everywhere; no execution
path added; no new routes (still 35); DB schema stays v7.
Coverage thresholds remain provisional. Bundle U (user-gated
verification) is not part of this release: the Playwright
Chromium download was not attempted. The known-defect count
remains zero — this release is feature completion, not repair.

- Bundle A (webhook stretch events): FE1's sink gains the two
  journal events scoped in v2.5.142 and source-pinned in
  v2.5.144. `cycle_withheld` fires once per recovery pass whose
  `recover_cycles()` count is >= 1 (the scanner and web-server
  startup call sites), payload `withheld_count` + `store` +
  `symbol`, with a per-process 300 s throttle so a flapping peer
  cannot spam it (suppression logged rate-limited; the event is
  not behind the setup-scoped AlertDeduplicator).
  `cycle_recovered` fires where `commit_cycle()`'s previously
  discarded return is `committed_after_recovery` (both commit
  call sites now capture it), payload `cycle_id` + `store` +
  `symbol`; the transition happens once per cycle, so the event
  needs no dedupe state. Both events ride the existing machinery
  unchanged — the single `--webhook-url` /
  `XAUUSD_ALERT_WEBHOOK_URL` config (no per-event toggles were
  added), the same URL validation, redirect policy and
  daemon-thread failure isolation, and the same default-off
  posture; the web app, which has no webhook flag, resolves its
  URL from the environment variable only. The delivery-failure
  log now names the payload's event. DOCS' webhook section is a
  three-event catalogue with trigger semantics and restart
  caveats. +17 tests.
- Bundle B (FE4 Phase 0 — multi-instance scanner recipe): a
  DOCS section (+ nav link) documenting and pinning the recipe
  that already works today — one standalone scanner instance
  per symbol, each in its own project folder (the runtime lease
  and data directory are anchored to the project folder, so two
  scanners from one copy cannot run at once), per-instance
  `--symbol` / `--ledger` / `--audit-log` / `--risk-state` /
  `--news-calendar` files named for the symbol, a per-instance
  `--webhook-url` (the shared env var is inherited by every
  instance and there is no cross-instance dedupe), and the
  honesty boundaries: the dashboard and Scan journal panel read
  only the web app's one database, and detector behaviour is
  validated for XAUUSD only. One sub-item is documented as not
  existing rather than invented: there are no per-instance MT5
  terminal/login flags (the feed uses the terminal's default
  initialisation), so all instances on a machine share the
  running terminal and its account. No code paths change.
  +7 tests, including a two-instance ledger isolation proof.

## v2.5.145

The single bundle picked from the v2.5.145 improvement audit —
the audit that gave the browser edition and the dependency
horizon their first deep pass, verified the W5 fix at eleven
adversarial shapes, and found one new Low on the install path.
Research-only safety boundary unchanged: execution remains
disabled everywhere; no execution path added; no new routes;
DB schema stays v7. Coverage thresholds remain provisional.
FE4 Phase 0 and the webhook stretch events were not picked and
are not in this release. Bundle U (user-gated verification) is
not part of this release: the Playwright Chromium download was
not attempted. With this fix, the known-defect count at every
severity is zero again.

- Bundle A (setup Python floor honesty, audit F1):
  `SETUP_WINDOWS.bat` accepted a 64-bit Python 3.11 as a
  fallback, but the pinned numpy 2.5.5 / scipy 1.18.1 declare
  `requires_python >=3.12` — on a 3.11-only machine setup
  created the venv, its own `pip install` could not resolve,
  retried three times and exited with a generic failure that
  never named the cause setup itself had accepted. The 3.11
  fallback is dropped: setup requires 64-bit Python 3.12 up
  front (the generic `python` probe and the existing-venv
  validity check accept exactly 3.12, so a 3.11-built venv is
  rebuilt), and the not-found / error text states the 3.12
  requirement at the point of detection. Guard tests pin the
  floor statically and tie it to the motivating pins (no
  Windows or 3.11 interpreter exists in the build environment;
  runtime verification on 3.11/Windows was not possible and
  the fix is not claimed as runtime-proven). Ride-alongs
  (audit §3.6 Info items): the browser edition page's desktop
  badge names the current desktop version instead of v2.5.135,
  guarded against `build_info.VERSION`; the browser README no
  longer cites `../HOST_ACCESS_SECURITY_REPORT.md`, a file
  that exists nowhere in the shipped package.

## v2.5.144

The single bundle picked from the v2.5.144 improvement audit —
the audit that attacked v2.5.143's Bundles A+B at their edges
and found them holding, with one new Low. Research-only safety
boundary unchanged: execution remains disabled everywhere; no
execution path added; no new routes; DB schema stays v7.
Coverage thresholds remain provisional. FE4 Phase 0 and the
webhook stretch events were not picked and are not in this
release. Bundle U (user-gated verification) is not part of
this release: the Playwright Chromium download was not
attempted. With this fix, the known-defect count at every
severity is zero.

- Bundle A (webhook config completeness): a webhook URL with
  embedded credentials (`http://user:pass@host/…`) passed the
  http/https + host validation but could never deliver —
  urllib keeps userinfo in `Request.host`, so delivery
  attempted a DNS lookup of the literal `user:pass@host`
  string (and a proxy environment misrouted it the same way),
  surfacing as a misleading network-flavoured failure for a
  configuration error (W5). `_url_problem` now rejects
  userinfo at config load (feature off, one configuration
  error) and at delivery (refused, never attempted). The
  rejection names the problem class only — credentials are
  never logged — and token-in-path URLs (the common chat/ntfy
  pattern) are unaffected and still deliver. DOCS webhook
  section states the rejection and gains the one-sentence
  proxy-environment note. Ride-along (audit §3.3): the
  browser edition README's desktop pointer now names the
  current START_HERE instead of v2.5.136's.

## v2.5.143

The two bundles picked from the v2.5.143 improvement audit — the
audit of the v2.5.142 feature surface (journal panel + route,
webhook alerts, digest CLI, doctor CLI), which found the surface
sound where it matters and returned two Low findings in the
webhook's delivery edges, one Low in the digest's scheduling
recipe, and an Info tail. Research-only safety boundary
unchanged: execution remains disabled everywhere; no execution
path added; no new routes; DB schema stays v7. Coverage
thresholds remain provisional. FE4 Phase 0 and the webhook
stretch events were not picked and are not in this release.
Bundle U (user-gated verification) is not part of this release:
the Playwright Chromium download was not attempted.

- Bundle A (webhook delivery honesty): POST-downgrading
  redirects (301/302/303) are refused by a custom redirect
  handler and rate-logged as delivery failures instead of
  silently dropping the payload behind a receiver 200;
  method-preserving 307/308 redirects are followed with the
  body intact (W1). Request construction moved inside
  `_deliver`'s try, so its "never raises" contract holds for
  malformed URLs; scheme validation (http/https + host) at
  config load and again at delivery — an undeliverable URL is
  a logged configuration error with the feature off, and
  `file://` no longer counts as a delivery (W2). DOCS webhook
  wording corrected: 5-second *socket* timeout, not a deadline
  (W3), and the in-memory cooldown can re-alert once after a
  scanner restart (W4). Default-off, flag-over-env precedence,
  host-only failure logging and daemon-thread isolation are
  unchanged.
- Bundle B (docs & digest polish): the DOCS Task Scheduler
  recipe names the full path to the project's `.venv`
  interpreter (and the cron line its Linux counterpart)
  instead of bare `python`, which a scheduled task — having no
  activated environment — could resolve to an interpreter
  without the pinned deps, silently never running the digest
  (D1). The digest label keeps the requested unit:
  `--period 24h` is headed "24h", not "1d" (D2).
  `recent_cycles()` clamps `float('inf')` like every other
  out-of-range limit (J2). Stale-prose trio corrected: README
  names the `patterns/` package, the smoke doc's intro no
  longer presents v2.5.137 as current, and its MetaTrader5
  check tag reads "(check added in v2.5.141)". The digest
  gained a minimal print stylesheet (D4).

## v2.5.142

The feature programme from the v2.5.142 improvement audit — the
three bundles picked from its scoped feature list (FE2+FE6, FE1,
FE3). Research-only safety boundary unchanged: execution remains
disabled everywhere; no execution path added; the one new route is
read-only and the one new network behaviour is an outbound,
off-by-default alert POST. DB schema stays v7. Coverage thresholds
remain provisional. Bundle U (user-gated verification) is not part
of this release: the Playwright Chromium download was not
attempted.

- FE2 (journal/health UI): the scan-cycle journal is visible for
  the first time. `database.recent_cycles()` is its first list
  read (with `cycle_summary_since` / `setups_resolved_since`
  windowed companions); new read-only `GET /api/system/cycles`
  returns the newest cycles with the 300 s lease; the dashboard
  gains a Scan journal panel (tokens-only styling, text-labelled
  state chips for committed / committed_after_recovery /
  recovered_incomplete / staged incl. heartbeat-stale, the
  plain-language recovery caption, and the honest empty state).
  DOCS gains a "Scan journal" section.
- FE6 (`doctor_cli.py`): a read-only first-run self-check on the
  snapshot_cli idiom — Python version, pinned-dependency imports,
  MetaTrader5 presence (the shared Bundle A guidance wording),
  both databases via read-only URI + PRAGMA reads (never migrates
  or mutates; tests assert file hashes unchanged, corrupt DB
  included), data-dir writability, port 5000, and the docs-
  reference extraction as a runtime check. PASS/WARN/FAIL lines;
  exit non-zero only on FAIL. DOCS gains a "First-run check"
  section; START_HERE gains the doctor step.
- FE1 (webhook alerts): the standalone scanner can POST one
  `setup_admitted` event (grade/pattern/levels/paper trade id —
  the toast's research fields) at the existing fire_alert moment,
  deduplicated by the AlertDeduplicator as before. New
  `webhook_alerts.py`: stdlib urllib only, 5 s timeout,
  fire-and-forget daemon thread (a hanging/refusing endpoint can
  never stall or fail a scan cycle), failures rate-logged with
  host only. Config: `--webhook-url` flag /
  `XAUUSD_ALERT_WEBHOOK_URL`; **off by default**, no URL in
  shipped code, no inbound surface added. The audit's optional
  stretch events (cycle_withheld / cycle_recovered) are not
  included — they were scoped as optional and not picked. DOCS
  gains a "Webhook alerts" section.
- FE3 (research digest): `digest_cli.py` renders the reconciled
  analytics packet plus the period's resolved setups and journal
  counts into one standalone HTML file in `data/digests/`
  (token values inlined; no external references). Honesty states
  are inherited from the packet's own fields — PRELIMINARY badge,
  "Partially verified" head for witness-less long histories,
  empty period reported as empty, unreadable DB as unavailable —
  never upgraded. No in-app scheduler; DOCS ships the Windows
  Task Scheduler recipe and a cron line.

## v2.5.141

Bundle A ("first-run honesty") of the v2.5.141 improvement audit —
the entire remaining code backlog from that audit (zero High, zero
Medium findings; the audit's verdict is that the code side is
finished). Research-only safety boundary unchanged: execution
remains disabled everywhere; no execution path added. DB schema
stays v7. Coverage thresholds remain provisional. Bundle U
(user-gated verification) is not part of this release: the
Playwright Chromium download was not attempted.

- F1: the setup instructions named a launcher that does not exist —
  `START_HERE` and `WINDOWS_MT5_SMOKE.md` pointed at the wrong
  batch-file name; the web launcher is `START.bat`. Corrected in
  the current START_HERE (`START_HERE_v2.5.141.md`) and the smoke
  doc (historical START_HEREs are release records — left as-is).
  New regression test (`test_v25141_bundle_a.py`): every file named
  in the current START_HERE and the smoke doc must exist in the
  shipped tree, so prose references are guarded like code ones.
- F2: the standalone scanner's MetaTrader5 import is now guarded,
  mirroring server.py: without the package, `python scanner.py`
  prints the one-line "NOT FOUND — pip install MetaTrader5"
  guidance and exits 1 instead of dying with a raw import
  traceback. Behaviour with MetaTrader5 installed is unchanged.
- F3: a corrupt/unreadable database at startup still fails closed
  and leaves the file byte-identical (semantics unchanged), but
  both entry points now print recovery guidance first: the
  database path, the untouched-file guarantee, and the restore
  path — `snapshot_cli.py restore` for the web research database,
  the pre-migration backups beside the ledger for the standalone
  scanner (see DOCS, "Backups & snapshots").
- Suite-count drift corrected: the Playwright runner executes
  **47** suites (37 desktop + 10 browser edition), not 46 —
  corrected in README, the runner header comment, the unlock
  checklist, and (as an erratum) the v2.5.140 entry below.

## v2.5.140

The v2.5.140 programme (Bundles A–C of the v2.5.140 improvement
audit, plus Bundle U's agent-side parts): the packet closed at the
final layer, the journal made truthful, and housekeeping decided
rather than deferred. Research-only safety boundary unchanged:
execution remains disabled everywhere; no execution path added.
DB schema stays v7 (the new journal state is a state value, not a
schema change). Coverage thresholds remain provisional.

- Bundle A (close the packet, finally): reconciliation layer 4.
  The analytics producer emits `curve_witness` (largest single
  win/loss, drawdown peak/trough with trade indices) and
  `curve_segments` (cumulative R at every 50-trade boundary);
  `classify()` bounds every published curve step by the witnessed
  per-trade maxima, cross-checks segments against the curve and the
  reconciled total, and anchors the drawdown witness to
  `max_drawdown_r`. The audit's constructed +102R beyond-window
  fabrication now classifies "unavailable". A truncated packet
  (>50 trades) without witnesses classifies "partial" — the
  dashboard renders it as "Partially verified" — because pre-window
  segment/witness values are producer assertions bounded by the
  gross totals only; that residue is documented in the classifier.
  Cohort `by_grade` `total_r` cross-sums to the packet total when
  all cohorts are comparable (the admitted-gap comment is gone);
  rendered `recent_trades` records are validated (direction,
  price geometry vs pnl sign, rr vs implied reward/risk,
  confidence 0–100, id/method, parseable-timestamp ordering);
  `research_profile` is validated against the known status
  vocabulary (VERIFIED requires a 64-hex digest and a symbol;
  OFFLINE must not carry one). Every rendered analytics field is
  now reconciled or explicitly labelled partial. Also: the missing
  test for the v2.5.139 server heartbeat-warning branch.
- Bundle B (journal truthfulness): cycle heartbeats are periodic —
  new `cycle_heartbeat.py` daemon timer (60 s vs the 300 s lease,
  best-effort) wired into both scan loops, in addition to the
  per-phase beats. `commit_cycle` in both journal stores
  (database.py, trade_ledger.py) returns its outcome ('committed',
  'already_committed', 'unknown', 'committed_after_recovery'); a
  reaped cycle whose owner later finishes transitions to
  `committed_after_recovery` instead of staying permanently
  mislabelled. T4 resolved by narrowing wording (option b): DOCS
  and `snapshot_cli.py` state the restore guard's exact scope —
  runtime-lease holders only; lease-less direct writers
  (ledger_cli, database scripts) must be stopped manually.
- Bundle C (housekeeping, decided): T5 DECISION — the per-release
  test-file layout is accepted as the permanent convention
  (rationale in `tests/INDEX.md`: two consolidation tranches moved
  the module count up, 203 → 207; remaining cross-test imports are
  load-bearing; shared helpers already live in `tests/fixtures/`
  + `tests/scope_builder.py`). All "incremental migration"
  language removed from the docs; no test file moved or deleted.
  V2: `backtest_page.js` static inline styles migrated to utility
  classes; the 6 data-driven ones are under the scan cap.
- Bundle U (agent-side): the Playwright Chromium download was
  attempted once under this programme's approval; the runtime
  approval card timed out (sixth release) — the 47 browser suites
  remain unrun. `XAUUSD-UNLOCK-CHECKLIST.md` (shipped alongside
  the release report) lists the user actions that unlock CI, the
  Windows/MT5 smoke session, and the real-feed threshold day.

## v2.5.139

The v2.5.139 programme (Bundles A–E of the v2.5.139 improvement
audit): the packet closed at the third layer, the cache made real,
backups given a user surface, and the tail finished. Research-only
safety boundary unchanged: execution remains disabled everywhere;
no execution path added. DB schema stays v7 (the analytics revision
counter is an idempotent side table, not a schema bump).

- Bundle A (close the packet): `classify()` reconciles the packet's
  `coverage` block (state counts must sum to total_trades), the
  `sample_gate` block (recomputed from resolved counts vs the
  configured threshold of 30), the resolution model, legacy
  unrevalidated counts, and equity-curve magnitudes against the
  recent-trades window (increments beyond the window stay
  sign/endpoint-verified only — stated limit). The PRELIMINARY badge
  derives from the validated gate on dashboard and Analytics; the
  dashboard coverage line renders all five states. Snapshot restore
  verifies schema version before swapping (newer refused, live data
  untouched; older migrates on next open) and preserves the current
  `research_export.json` under a timestamped name.
- Bundle B (make the cache real): analytics-cache invalidation is
  scoped to proven analytics inputs — revision triggers on `setups`
  and `setup_coverage` only (new `analytics_state` table). Tick and
  signal writes no longer bust the cache; measured interleaved
  hit rate 0% → 95%, and an outcome write still invalidates.
  `heartbeat_cycle()` is wired into both the server scan loop and
  the standalone scanner, making the 300 s cycle-journal lease real.
- Bundle C (backup a user can use): new `snapshot_cli.py`
  (create/list/restore; restore refuses while the runtime lease is
  held) and a DOCS backups section. MT5 reconnect gains bounded
  exponential backoff (2 s → 60 s with jitter). Aria pass for the
  backtest, radar and DOCS pages (landmarks, roles, labels).
- Bundle D (finish the tail): coverage attribution fixed —
  `tests/scope_builder.compile_production` compiles harness AST
  under the production file's real path (server.py 41% → 75%,
  scanner.py 75% → 82%, TOTAL 86% → 89%); the accidentally committed
  `.coverage` binary is untracked and ignored. Consolidation tranche:
  shared builders moved to `tests/fixtures/signal_builders.py` and
  `tests/fixtures/server_harness.py` (origins re-export). Static
  inline `style=` attributes migrated to utility classes
  (dashboard.html 40 → 6, dashboard_page.js 22 → 9, backtest.html
  14 → 1, radar.html 5 → 0; the rest are JS-driven) with scan caps.
  `tok()`/`color()` fallbacks are theme-aware.
- Bundle E (verification, unlocked): CI gains the `build_release`
  packaging step (still never run — no git remote; user action:
  `git remote add` + push). The MetaTrader5 5.0.45 pin is documented
  as deliberate (Windows-only verification) with a manual version
  check in `WINDOWS_MT5_SMOKE.md`; not bumped. Playwright Chromium
  download attempted once under this pick; the runtime approval card
  failed closed again — the browser suites remain unrun.

## v2.5.138

The v2.5.138 programme (Bundles A–E of the v2.5.138 improvement
audit): the contract closed at the second layer, one look actually
enforced, scale & recovery finished, and the builder seam paid off.
Research-only safety boundary unchanged: execution remains disabled
everywhere; no execution path added. DB schema v7 (backup-guarded
migration from v4/v5/v6; a v8 file is still rejected).

- Bundle A (close the contract): stored-outcomes reconciliation now
  also verifies average win/loss vs total R, profit factor vs gross
  win/loss, max drawdown vs the equity curve, EVERY curve point,
  group total_r cross-sums, the Wilson win-rate interval, and
  recent-trade pnl signs — contradictions hide the statistics, same
  UX as v2.5.137. The Analytics (backtest) page gained the full
  denominator and the PRELIMINARY sample-gate badge. mt5_feed no
  longer prints MT5 account login/server/balance.
- Bundle B (one look, actually): token DEFINITIONS now live only in
  static/tokens.css (parallel :root blocks removed from every page
  stylesheet, radar's forced dark colour-scheme removed); the
  dashboard's legacy second nav and all inline <style> blocks are
  gone (DOCS styles extracted); sub-11px text eliminated suite-wide
  with a regression scan; chart/canvas colours read the token
  palette in dashboard, backtest and terminal.
- Bundle C (scale & recovery): analytics results are cached on a
  data-version key (repeat call at 50k setups: ~1.28 s → ~0.01 s,
  byte-identical results) and pending resolution fetches the tick
  window once per cycle instead of per setup. Scan-cycle journals
  carry owner + heartbeat leases (schema v7); the standalone
  scanner journals into its own ledger with the same semantics —
  recovery never reaps a live peer's in-flight cycle. The coverage
  crossing check is tolerance-based (thresholds remain provisional).
  New data_snapshot module (verified snapshot/restore of the data
  directory) and 90-day signal-log retention.
- Bundle D (pay the seam): the scan loops resolve builders through
  explicit module-level ENGINE_BUILDERS registries; the ruff gate's
  per-file suppressions for server.py/scanner.py are removed
  (51 suppressed findings → 0). tests/fixtures/ package created and
  the first subsystem consolidation landed (analytics contracts);
  .coveragerc added (84% overall; server.py 41%, scanner.py 75%)
  with new server route/error-path tests.
- Bundle E (verification, unlocked — attempted): the Playwright
  Chromium download was attempted once under the bundle pick; the
  approval card timed out a fourth time, so the 48 browser suites
  remain not run. A CI workflow file (.github/workflows/ci.yml) now
  mirrors the local gates but has never run — the repo still has no
  git remote; enabling it needs one push. WINDOWS_MT5_SMOKE.md gains
  the real-feed coverage-threshold validation procedure (manual
  gate; thresholds stay provisional until it is run).

## v2.5.137

The v2.5.137 programme (Steps 0–5 of the combined improvement audit):
the Analytics Integrity line merged in, its contracts finished, and
the platform work completed. Research-only safety boundary unchanged:
execution remains disabled everywhere; no execution path added.

- Step 0 (merge): the C line ported stage by stage — trust overview,
  research completeness, cycle scoring + DB schema v5, history
  cohorts, H1 scoring, analytics contract — re-applied onto the
  extracted dashboard assets and canonical tokens (no third palette);
  C's DOCS content re-skinned onto desktop tokens; checklists merged.
- Step 1 (contracts & determinism): stored-outcomes classifier now
  reconciles expectancy, final cumulative R, curve_order and cohort
  wins (rounding-aware); contradictory packets hide statistics.
  `live_safety.js` requires a publication_id and fails closed on
  top-level/nested contradiction; the dashboard scan age reads the
  validated nested record. Saved-lead selection is deterministic
  (confidence, name, decision time, levels); ambiguous same-identity
  conflicting levels are withheld, never picked by input order.
- Step 2 (history clarity): full denominator (completed / pending /
  expired / errors with shares) beside the headline, backend
  sample_gate shown as a PRELIMINARY badge, recent observations as an
  accessible expandable list with full timestamps, tabular numerals.
- Step 3 (coverage & recovery): DB schema v6 (backup-guarded) adds a
  versioned per-observation quote-coverage record — first/last quote,
  sample count, max gap, interruptions, window completeness; states
  observed-crossing / insufficient-or-unknown / expiry / error;
  legacy rows are `unknown`, never retroactively reliable; thresholds
  configurable and provisional (not validated against a real feed).
  Scan-cycle journal with staged/committed markers and idempotent
  crash recovery; history is annotated, never rewritten.
- Step 4 (platform finish): shared test scope-builder + scan-loop
  logging (server prints 24→17, scanner 28→22; banners/UI kept);
  backtest/radar/terminal inline assets extracted to `static/` with a
  static cache policy; token aliases purged (605 uses) and the
  tokens.css fallback fixed; browser-edition `--green` renamed to
  `--accent`; ruff pinned and the gate extended to the browser
  edition; dependencies modernised to pandas 3.1.1 / numpy 2.5.5 /
  scipy 1.18.1 behind the full suite (pip-audit clean); benchmarks
  recorded in the implementation report.
- Step 5 (verification depth II): `patterns.py` split into the
  `patterns/` package by detector family (`import patterns`
  compatible, scan_all verified identical); bounded test
  consolidation (scope-builder + documented remainder); Playwright
  harness ready but the Chromium download approval timed out, so the
  browser suites remain not run, as in v2.5.135/v2.5.136.

## v2.5.136

The v2.5.136 improvement programme (Steps 0–5 of the independent
improvement audit). Research-only safety boundary unchanged:
execution remains disabled everywhere; no execution path added.

- Step 0: git baseline tagged `v2.5.135`; `requirements.txt` pinned to
  exact validated versions; pip-audit step added to
  `SETUP_WINDOWS.bat`; fixed two undefined-name (F821) defects in the
  scanner's fatal-error handler; `RELEASE_MANIFEST_v2.5.135.sha256`
  generated for the baseline; stale hand-written test count corrected
  (counts are generated by the release builder from now on).
- Step 1: this changelog and archive policy introduced; 395 historical
  per-release files moved to `archive/`; legacy `dashboard.py` retired
  to `archive/legacy/` (no production importer; its tests now exercise
  it from there); scripted release builder `build_release.py` produces
  a slim zip + both SHA-256 manifests + generated test count.
- Step 2: One Engine — the shared scan cycle (feed → frames → research
  packets → shared export snapshot) extracted to `scan_engine.py` and
  used by both `server.py:scanner_loop` and `scanner.py:XAUUSDScanner`;
  behaviour-preserving (same payloads, DB writes, cadence, failure
  handling); adapters keep their platform-specific tails.
- Step 3: One Look — canonical `static/tokens.css` (the two desktop token
  dialects converged; short names kept as documented aliases);
  dashboard.html inline CSS/JS and xau_terminal.html inline JS extracted
  to `static/` (dashboard.html 181,640 → 45,099 chars); browser edition
  rethemed to the desktop palette and system-ui type; DOCS.html gained a
  skip link and nav aria-label.
- Step 4: ruff (E9,F) gate at 0 with `ruff.toml` + `check_lint.py` wired
  into the release builder (server/scanner import surface documented as
  the engine dependency seam); logging adopted where the exec-scope test
  harnesses allow (scan-loop diagnostics keep print — see report);
  `tests/INDEX.md` subsystem map for the 185 test modules; breakpoints
  aligned from 15 ad-hoc values to 7 documented tiers; Chart.js vendored
  once (browser-edition duplicate removed; builder injects it, the dev
  server falls back to the canonical copy).
- Step 5: Playwright suites have one documented command
  (`npm run test:browser`, pinned playwright 1.49.1) — set up but not
  run (Chromium download needs approval); `WINDOWS_MT5_SMOKE.md` is the
  remaining manual gate.
