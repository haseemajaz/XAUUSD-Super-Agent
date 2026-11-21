# Changelog

All notable changes from v2.5.136 onward are recorded here.
Per-version changelogs up to v2.5.135 are preserved in `archive/`
(see `ARCHIVE_POLICY.md`).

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
