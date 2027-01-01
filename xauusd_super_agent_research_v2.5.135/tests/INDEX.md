# Test suite index (v2.5.160)

Generated map of the 251 test modules in this directory to the
subsystem they primarily cover. The suite is run with:

    python -m unittest discover -s tests

Per-release files (test_v25xx_*.py) are kept as immutable regression
evidence for the release that introduced them; new cross-cutting tests
should be named test_<subsystem>_*.py. This layout is PERMANENT —
see the consolidation decision below.

## Consolidation decision (v2.5.140, FINAL — audit T5)

DECISION: the per-release test-file layout is accepted as the
permanent structure of this suite. There will be no further
consolidation tranches and no subsystem merge programme.

Rationale, from three releases of evidence (v2.5.137 Step 5,
v2.5.138 T6, v2.5.139 T5, v2.5.140 audit T5):

- Incremental consolidation does not converge: after two deliberate
  tranches the module count went UP (203 → 207), because each release
  legitimately adds its own regression file faster than merges retire
  old ones.
- The remaining cross-test imports are load-bearing, not accidental:
  harness classes (PublicationEndpointTests, scope_packets) and the
  re-export shims are resolved by bare module name in exec-scope
  harnesses, and one suite depends on call-time module resolution
  through a shim. Moving files risks discovery/import breakage for
  zero behavioural gain.
- What consolidation was actually for — shared helpers in one place —
  is already achieved: `tests/fixtures/` (trade_builders,
  signal_builders, server_harness) and `tests/scope_builder.py` are
  the shared harness. New shared helpers go there, never in a test
  module.
- New tests go in the motivating release's bundle file
  (test_v25xxx_bundle_*.py) or in a subsystem file
  (test_<subsystem>_*.py). Per-release files are not edited after
  their release except for version-pin updates and deliberate,
  logged behaviour changes.

The historical "Consolidation status" sections below are kept as the
record of how this decision was reached; their forward-looking plans
are closed by this decision.

## Backtest (3)
- `test_event_backtester.py`
- `test_v2553_backtest_lifecycle.py`
- `test_v2554_backtest_evidence.py`

## Candle matrix & evaluation (4)
- `test_candle_logic.py`
- `test_candle_matrix.py`
- `test_v2565_candle_gate_integrity.py`
- `test_v2567_candle_arithmetic.py`

## Chart workspace & terminal UI (8)
- `test_chart_snapshot_consistency.py`
- `test_v25100_chart_navigation.py`
- `test_v25116_chart_controls.py`
- `test_v25134_chart_workspace.py`
- `test_v2593_workspace.py`
- `test_v2598_terminal_context.py`
- `test_v2599_chart_selection.py`
- `test_xau_terminal.py`

## Core behaviour (22)
- `test_asian_studies.py`
- `test_calibration.py`
- `test_data_manager.py`
- `test_drift_health.py`
- `test_gold_intelligence.py`
- `test_host_access_revision.py`
- `test_indicator_math.py`
- `test_market_change_availability.py`
- `test_market_context.py`
- `test_mtf_engine.py`
- `test_news_gate.py`
- `test_playbook_strategies.py`
- `test_portfolio_risk.py`
- `test_quote_integrity_revision.py`
- `test_regime_router.py`
- `test_retest_freshness.py`
- `test_risk_manager.py`
- `test_signal_lifecycle.py`
- `test_smc_price_action.py`
- `test_strategy_voter.py`
- `test_trade_ledger_checker.py`
- `test_windows_setup.py`

## Export & snapshots (6)
- `test_analysis_export.py`
- `test_v25118_market_snapshot.py`
- `test_v2526_research_snapshot.py`
- `test_v2535_snapshot_cadence.py`
- `test_v2552_reader_snapshots.py`
- `test_v259_export_ledger_integrity.py`

## Fibonacci / FVG research (3)
- `test_fib_fvg_analysis.py`
- `test_fib_fvg_research.py`
- `test_fib_fvg_tracker.py`

## Identity, provenance & session clock (7)
- `test_session_label_consistency.py`
- `test_v25111_identity_prefilter.py`
- `test_v25122_session_history.py`
- `test_v2523_identity_corrections.py`
- `test_v2537_provenance.py`
- `test_v2557_session_clock.py`
- `test_v2558_evaluation_clocks.py`

## Legacy, account & reporting (5)
- `test_demo_report.py`
- `test_legacy_account_presentation.py`
- `test_ma_rsi_analysis.py`
- `test_v25112_account_summary.py`
- `test_v2556_legacy_replay.py`

## Live publication & readiness (8)
- `test_alligator_context_publication.py`
- `test_session_context_publication.py`
- `test_v2520_tracker_publication.py`
- `test_v2521_live_readiness.py`
- `test_v2527_live_publication.py`
- `test_v2542_backup_publication.py`
- `test_v2566_readiness_binding.py`
- `test_v256_state_integrity.py`

## Opportunity radar (7)
- `test_opportunity_export_integrity.py`
- `test_opportunity_radar.py`
- `test_trade_radar.py`
- `test_v25109_radar_filters.py`
- `test_v2511_radar_integrity.py`
- `test_v25124_overview_radar.py`
- `test_v25125_radar_cards.py`

## Per-release regression suites (76)
- `test_v24_research_accuracy.py`
- `test_v25101_indicator_presentation.py`
- `test_v25102_alert_presentation.py`
- `test_v25104_presentation.py`
- `test_v25105_timeframe_navigation.py`
- `test_v25106_drawing_palette.py`
- `test_v25107_overview_panels.py`
- `test_v25108_strategy_views.py`
- `test_v2510_context_integrity.py`
- `test_v25110_setup_controls.py`
- `test_v25111_status_readability.py`
- `test_v25113_navigation.py`
- `test_v25114_signal_list.py`
- `test_v25115_strategy_filters.py`
- `test_v25117_signal_categories.py`
- `test_v25119_signal_detail.py`
- `test_v25120_bias_context.py`
- `test_v25121_signal_cards.py`
- `test_v25123_review_navigation.py`
- `test_v25126_connection_help.py`
- `test_v25127_stored_outcomes.py`
- `test_v25128_research_alert.py`
- `test_v2512_pre_enhancement_integrity.py`
- `test_v25130_selection_refresh.py`
- `test_v25131_signal_list_accuracy.py`
- `test_v25135_history_and_feed.py`
- `test_v2513_operational_boundaries.py`
- `test_v2514_admission_integrity.py`
- `test_v2515_recovery_integrity.py`
- `test_v2516_profile_quote_integrity.py`
- `test_v2518_integration_integrity.py`
- `test_v2519_research_boundaries.py`
- `test_v251_bugfixes.py`
- `test_v2522_admission_lineage.py`
- `test_v2524_web_resolution.py`
- `test_v2525_research_profile.py`
- `test_v2528_runtime_ownership.py`
- `test_v252_integrity.py`
- `test_v2531_external_context.py`
- `test_v2532_evidence_readers.py`
- `test_v2533_numerical_reporting.py`
- `test_v2534_research_inputs.py`
- `test_v2536_tick_integrity.py`
- `test_v2538_shutdown_serialization.py`
- `test_v2539_http_boundary.py`
- `test_v253_deep_audit.py`
- `test_v2541_sqlite_migrations.py`
- `test_v2543_sqlite_cleanup.py`
- `test_v2544_binding_boundary.py`
- `test_v2545_transaction_quarantine.py`
- `test_v2546_runtime_quarantine.py`
- `test_v2547_check_atomicity.py`
- `test_v2548_close_excursions.py`
- `test_v2549_close_outcomes.py`
- `test_v254_pre_enhancement.py`
- `test_v2550_mark_excursions.py`
- `test_v2551_stored_outcomes.py`
- `test_v2555_monte_carlo.py`
- `test_v2559_scoring_boundaries.py`
- `test_v255_validation_audit.py`
- `test_v2560_ranking_confluence.py`
- `test_v2561_voter_integrity.py`
- `test_v2562_regime_routing.py`
- `test_v2563_indicator_integrity.py`
- `test_v2564_ma_rsi_integrity.py`
- `test_v2568_audit_acceptance.py`
- `test_v2568_peer_validation.py`
- `test_v257_operational_integrity.py`
- `test_v258_evidence_integrity.py`
- `test_v2592_dashboard.py`
- `test_v2592_lifecycle.py`
- `test_v2594_interface.py`
- `test_v2595_presentation.py`
- `test_v2596_study_presentation.py`
- `test_v2597_replay_presentation.py`
- `test_v25_validation_and_ticks.py`

## Position sizing (2)
- `test_v2530_broker_sizing.py`
- `test_v2540_generic_sizing.py`

## Scanner lifecycle & regressions (29)
- `test_server_hardening.py`
- `test_v22_hardening.py`
- `test_v23_hardening.py`
- `test_v2517_startup_hotfix.py`
- `test_v2529_resource_failures.py`
- `test_v2568_deeper_regressions.py`
- `test_v2569_regressions.py`
- `test_v2570_regressions.py`
- `test_v2571_regressions.py`
- `test_v2572_regressions.py`
- `test_v2573_regressions.py`
- `test_v2574_regressions.py`
- `test_v2575_regressions.py`
- `test_v2576_regressions.py`
- `test_v2577_regressions.py`
- `test_v2578_regressions.py`
- `test_v2579_regressions.py`
- `test_v2580_regressions.py`
- `test_v2581_regressions.py`
- `test_v2582_regressions.py`
- `test_v2583_regressions.py`
- `test_v2584_regressions.py`
- `test_v2585_regressions.py`
- `test_v2586_regressions.py`
- `test_v2587_regressions.py`
- `test_v2588_regressions.py`
- `test_v2589_regressions.py`
- `test_v2590_regressions.py`
- `test_v2591_regressions.py`

## v2.5.136 programme (this release) (6)
- `test_v25136_step0_foundations.py`
- `test_v25136_step1_foundations.py`
- `test_v25136_step2_one_engine.py`
- `test_v25136_step3_one_look.py`
- `test_v25136_step4_hygiene.py`
- `test_v25136_step5_verification.py`
## Analytics integrity merge (v2.5.137, from the C line)
- `test_analytics_contracts.py` — consolidated in v2.5.138 (T6) from
  `test_analytics_contract_revision.py` + `test_history_cohort_revision.py`
  (all 14 test methods preserved; shared builders in
  `tests/fixtures/trade_builders.py`).
- `test_cycle_scoring_revision.py`
- `test_integrity_release.py`
- `test_research_integrity_next.py`
- `test_trust_overview_scope.py`

## v2.5.137 programme steps

- `test_v25137_step1_contracts.py` — Step 1: analytics-contract mutation
  probes, isFresh fail-closed probes, saved-lead determinism/withholding.
- `test_v25137_step2_history.py` — Step 2: history denominator, sample
  gate badge, expandable recent-observations list, tabular numerals.
- `test_v25137_step3_coverage.py` — Step 3: quote-coverage assessment
  acceptance cases, coverage persistence, cycle-journal crash recovery.
- Step 4a adds `tests/scope_builder.py` (shared exec-scope builder:
  logging/log/logger names for the 17 exec-harness files).
- `test_v25137_step4_platform.py` — Step 4: extraction II, cache
  policy, token purge, browser --accent, ruff gate, logging counts.

## v2.5.138 programme bundles

- `test_v25138_bundle_a.py` — Bundle A: stored-outcomes reconciliation
  layer 2 (audit T1 probes), Analytics-page denominator/sample gate
  (V2), MT5 account-print privacy (T7).
- `test_v25138_bundle_b.py` — Bundle B: tokens.css sole definition
  site, 11px font floor, single dashboard nav, no inline <style>,
  token-read chart colours.
- `test_v25138_bundle_c.py` — Bundle C: analytics cache differential +
  invalidation, single-fetch tick resolution, cycle-journal lease in
  both stores, coverage crossing tolerance, snapshot/restore drill,
  log retention.
- `test_v25138_bundle_d.py` — Bundle D: ENGINE_BUILDERS registry seam
  assertions, no per-file ruff ignores for the scan hosts, server
  route/error-path tests (pages, ping, state, status, 404/405,
  invalid timeframe).

## v2.5.139 programme bundles

- `test_v25139_bundle_a.py` — Bundle A: stored-outcomes reconciliation
  layer 3 (coverage block, sample gate, resolution model, curve
  magnitudes vs recent_trades), dashboard coverage line renders all
  five states, snapshot restore schema-version check + export
  preservation.
- `test_v25139_bundle_b.py` — Bundle B: analytics-cache invalidation
  scoped to setups/coverage writes (tick/signal writes keep the
  cache), cycle heartbeat wired into both scan loops (long-cycle
  lease test).
- `test_v25139_bundle_c.py` — Bundle C: snapshot CLI surface, MT5
  reconnect backoff, aria pass floors for backtest/radar/DOCS.
- `test_v25139_bundle_d.py` — Bundle D: consolidation tranche counts,
  coverage attribution via production filenames, `.coverage` artifact
  un-tracked, inline-style caps, theme-aware tok() fallbacks.

## v2.5.140 programme bundles

- `test_v25140_bundle_a.py` — Bundle A: stored-outcomes reconciliation
  layer 4 (producer curve witnesses + 50-trade segments; beyond-window
  magnitudes bounded; witness-less truncated packets classify
  'partial'), cohort by_grade total_r cross-sum, recent_trades record
  validation, research_profile validation, server heartbeat-warning
  branch.
- `test_v25140_bundle_b.py` — Bundle B: journal truthfulness —
  commit_cycle return vocabulary + committed_after_recovery in both
  stores, CycleHeartbeat timer (periodic beats keep a long-phase cycle
  unreaped), loop wiring, T4 restore-guard wording scope.
- `test_v25140_bundle_c.py` — Bundle C: housekeeping decided — the
  consolidation decision is recorded in this index and the forward
  migration language is gone; backtest_page.js inline styles under
  the scan-cap regime (static ones migrated to utility classes, the
  6 data-driven ones capped).

## v2.5.141 programme bundles

- `test_v25141_bundle_a.py` — Bundle A: first-run honesty — every
  file named in the current START_HERE and WINDOWS_MT5_SMOKE.md
  exists in the shipped tree (F1); scanner without MetaTrader5
  exits 1 with the guidance, no traceback (F2); corrupt DB at
  startup prints the recovery guidance at both entry points and
  leaves the file byte-identical (F3).

## v2.5.142 programme bundles

- `test_v25142_fe2_fe6.py` — FE2 + FE6: recent_cycles() journal
  list read (ordering, limit, every state incl. a real
  recover→commit committed_after_recovery), cycle_summary_since
  window counts, GET /api/system/cycles route (payload shape,
  503 without DB, GET-only, untrusted Host 403), dashboard panel
  contract (markup, state coverage, tokens-only CSS), DOCS
  journal/doctor sections; doctor_cli subprocess probes (fresh
  install warns-but-passes, valid DBs pass with hashes unchanged,
  corrupt DB FAILs with hashes unchanged, newer schema FAILs).
  The panel's JS helpers are unit-tested in
  `tests/journal_panel.test.cjs` (Node suite).
- `test_v25142_fe1.py` — FE1: webhook alerts — config resolution
  (off by default; env var; scanner flag), payload shape,
  disabled = no dispatch, enabled POSTs to a local receiver,
  AlertDeduplicator parity (same setup twice -> one alert),
  hanging/refusing endpoints never delay or raise into the alert
  path, failure logging never leaks the full URL (host only).
- `test_v25142_fe3.py` — FE3: research digest — headline-state
  inheritance (PRELIMINARY badge, witness-less >50-trade packet
  headed 'Partially verified', witnessed packet ready, not-ready
  empty, error unavailable), fixture-packet render (period totals
  and grade mix, coverage, journal counts, standing wording),
  empty period as an honest empty digest, standalone output (no
  external references, token values inlined), CLI write + bad
  period usage error, and setups_resolved_since window semantics
  against a seeded database.

## v2.5.143 programme bundles

- `test_v25143_bundle_a.py` — Bundle A: webhook delivery honesty —
  POST-downgrading redirects (301/302/303) are logged delivery
  failures with nothing reaching the redirect target, while
  method-preserving 307/308 redirects deliver the payload intact
  (W1); malformed / non-http(s) URLs never raise out of _deliver,
  are rejected at config load with a host-free configuration
  error, and a notify on a bad URL leaves the delivery thread
  alive and stderr clean (W2); DOCS contract pins the corrected
  socket-timeout and restart-duplicate wording (W3/W4).
- `test_v25143_bundle_b.py` — Bundle B: docs & digest polish —
  Task Scheduler recipe and cron line invoke the project venv's
  interpreter, not bare `python` (D1); digest period label keeps
  the requested unit end-to-end (period_label, collect, CLI JSON)
  while a bare-timedelta collect keeps the derived label (D2);
  recent_cycles clamps infinite/NaN limits instead of raising
  OverflowError (J2); the digest render carries the minimal
  print block (D4); stale-prose guards for the README `patterns/`
  package reference and the smoke doc's intro/version tag.

## v2.5.144 programme bundles

- `test_v25144_bundle_a.py` — Bundle A: webhook config
  completeness — credential-bearing URLs (user@, user:pass@,
  encoded credentials, password-only, https) are rejected by
  _url_problem at config load (feature off, one configuration
  error) and refused at delivery with the receiver seeing
  nothing (W5); no credential string appears in any captured
  log output; token-in-path URLs are still accepted and
  deliver; DOCS contract pins the credentials-rejected and
  proxy-environment wording.

## v2.5.145 programme bundles

- `test_v25145_bundle_a.py` — Bundle A: setup Python floor
  honesty — SETUP_WINDOWS.bat carries no Python 3.11 acceptance
  in any shape (fallback probe, accepted version tuples, venv
  validity check), its not-found / error text names the 3.12
  requirement, and the floor is tied to the pinned numpy/scipy
  whose requires_python motivates it (F1); browser ride-alongs:
  the page's desktop badge equals build_info.VERSION and the
  browser README has no dangling report citation.

## v2.5.146 programme bundles

- `test_v25146_bundle_a.py` — Bundle A: webhook stretch events —
  cycle_withheld (once per recovery pass withholding >= 1 cycle,
  per-process 300 s throttle, payload count + store) and
  cycle_recovered (once per committed_after_recovery transition,
  no dedupe state) ride the FE1 sink: payload shapes, off by
  default, throttle suppression logged rate-limited, trigger
  sequences against both journal stores (withheld -> recovered
  pair fires exactly once each; plain commit and empty recovery
  fire nothing), dead/hanging endpoints never affect the journal,
  scanner + server call-site wiring pins, no-new-config-surface
  pin, DOCS event catalogue.
- `test_v25146_bundle_b.py` — Bundle B: FE4 Phase 0
  multi-instance recipe — every flag the DOCS recipe names exists
  in `scanner.py --help` (--terminal/--login were honestly absent
  then; v2.5.147 Bundle B added them and the pin became a
  presence pin), the recipe's honesty statements are pinned in
  DOCS, and
  two TradeLedger instances bound to different symbols/accounts
  provably do not cross-contaminate (journal, recovery, commit
  and profile binding all stay per-instance).

## v2.5.147 programme bundles

- `test_v25147_bundle_a.py` — Bundle A: the FE4 recipe's copy
  instruction (v2.5.147 audit F1) — the recipe now instructs
  copying the whole extracted package folder (project folder +
  browser_edition sibling), and the guard pins that wording
  against doctor_cli's sibling resolution, exercised
  behaviourally: the full package layout passes doctor's docs
  check, an inner-folder-only copy fails it naming
  serve_browser.py. Plus the recipe's calendar-seeding clause.
- `test_v25147_bundle_b.py` — Bundle B: per-instance MT5
  terminal selection — MT5Feed passes exactly the configured
  selection to mt5.initialize (bare call by default, path/login
  kwargs only as provided, never a password), an asserted
  --login is verified against the connected account after init
  and a mismatch fails the connect closed (one attempt, clear
  message, backoff) with no scan proceeding; scanner CLI/config
  plumbing pins and per-parser isolation.

## v2.5.149 programme bundles

- `test_v25149_bundle_a.py` — Bundle A: packaging strays (audit
  P1) — dirty fixture trees planted with .ruff_cache/.pytest_cache/
  .mypy_cache/__pycache__, .coverage(+suffix), *.lock, *.db, *.pyc
  yield none of them from the main or browser packaging walks while
  real files still ship; browser/main share the cache exclusions;
  pandas 3.1.2 / ruff 0.17.7 patch pins.

- `test_v25149_bundle_b.py` — Bundle B: GitHub presentation —
  CI badge points at this repo's ci.yml, README screenshot is a
  tracked file captioned as synthetic demo data, latest-release
  link present, safety boundary + honest-gaps wording intact,
  SECURITY.md boundary/secrets rules, social preview exactly
  1280x640 PNG. Skips cleanly from an extracted slim zip (root
  community files do not ship).

- `test_v25149_bundle_c.py` — Bundle C: journal filtering +
  honesty visibility — exact-state filter in recent_cycles and
  validated/capped ?state=/?limit= params on the existing cycles
  route (bad params are 400, never unfiltered; filtering never
  upgrades a state), panel chips cover every journal state,
  provisional coverage thresholds (300 s / 2 samples) single-sourced
  and printed in digest + dashboard with observed gap/sample
  extremes, doctor webhook line (host only, credentials never
  leaked). Node side: filter-URL/empty-message tests in
  `tests/journal_panel.test.cjs`.

## v2.5.150 programme bundles

- Bundle A (hardening, audit M1/L1–L5): the dirty-tree fixture in
  `test_v25149_bundle_a.py` now plants the full never-ship class
  (.env*/local config, logs, runtime state, db sidecars, *.sqlite*,
  case-insensitive variants, .git/, htmlcov/, .pyo/.venv/
  node_modules, symlinks) and the dead WRAPPER_EXCLUDE_DIRS is
  pinned absent. `test_v25150_bundle_a.py` — empty/repeated
  ?state=/?limit= are 400 with strict-digit limits, panel refresh
  race guard + persisted filter (Node side in
  `tests/journal_panel.test.cjs`), coverage thresholds/observed
  render independently of packet counts in digest + dashboard,
  webhook port/host validation shared by load/delivery/doctor
  with the flag-precedence caveat on every doctor line and zero
  secret leakage.
- Bundle B (Pages demo + Chart.js 4.6.3): `test_v25150_bundle_b.py`
  — vendored chart.umd.js pinned byte-identical to the
  registry-verified npm chart.js@4.6.3 dist (222,339 B, SHA-256 in
  THIRD_PARTY_NOTICES/VENDOR.md), Node-load API surface (own/
  defaults keys, controllers auto-registered, destroy/update),
  pages.yml staging allowlist pinned to serve_browser ASSETS +
  licence (main-only, least-privilege), index.html meta-CSP =
  header CSP minus frame-ancestors, README live-demo link with
  indicative/no-scanner-logic note. Rendering unverified headless.
- Bundle C (journal + doctor parity): `test_v25150_bundle_c.py` —
  ?window=24h|7d|30d on the existing cycles route (still 35;
  empty/repeated/unknown window is 400, never all-time; bound
  echoed as filter.since_utc), recent_cycles since_utc predicate
  (inclusive, offset-normalised, invalid bound is ValueError;
  state+window combine, states never upgraded), panel window
  chips (aria-pressed, persisted, race-guarded; Node helpers in
  `tests/journal_panel.test.cjs`), doctor coverage line
  (provisional thresholds single-sourced + observed extremes via
  the doctor's read-only URI against --data-dir, honest
  unavailable states, hashes unchanged). Deliberate logged edits
  to `test_v25149_bundle_c.py`/`test_v25150_bundle_a.py`/
  `test_v25142_fe2_fe6.py` fakes for the expanded filter metadata
  contract and shared chip wiring.
- Bundle D (webhook operability): `test_v25150_bundle_d.py` —
  per-event toggles (`--webhook-events` /
  `XAUUSD_ALERT_WEBHOOK_EVENTS`, default all-on, invalid selection
  disables all and never echoes unknown tokens), gating inside
  `notify_*` covering all call sites, scanner `--webhook-test`
  labelled ping (exit 0/1/2, same URL/redirect/credential rules,
  not gated by toggles), INFO outcome log lines
  (`outcome=delivered|skipped`, rate-limited
  `outcome=failed`, host-only), doctor line reflects selection
  with zero secret leakage.

## v2.5.151 programme bundles

- Bundle A (hardening, audit B-L1/B-L2/B-L3 + Info):
  `test_v25151_bundle_a.py` — 307/308 redirect target revalidation
  (cross-host / https-to-http / credential-bearing refused,
  outcome log names the actual target host, same-host payload
  intact), explicit `--webhook-url` load-time validation +
  `--webhook-url ""` off switch overriding the env var,
  `notify_setup_admitted` never-raise parity, doctor read-only
  URI percent-quoting (`#`/`%`/space paths, no stray file, no
  false PASS), closed-WAL doctor leaves no -shm/-wal and reads
  read-only dirs (immutable when no live sidecar; live WAL still
  read through sidecars), connect timeout= on locked DB, NULL
  coverage extremes and huge-gap wording, directory-as-scanner.db
  not "no database yet", Pages guard pinning (exact top/job
  permissions, exact trigger paths, exact _site staging write
  shape — mutation-proven), browser referrer meta + data:
  favicon, browser README version guard.
- Bundle B (alert-history lite + toggle visibility):
  `test_v25151_bundle_b.py` + `tests/webhook_status.test.cjs` —
  dispatch-time outcome JSONL (`data/webhook_outcomes.jsonl`;
  ts/event/outcome/host-only/error-or-reason/process, fixed
  field whitelist, secret-leak probes for token-path, userinfo
  and query-secret URLs), failures recorded independent of the
  300 s rate limiter, skipped/suppressed counted honestly,
  best-effort write never fails delivery, bounded prune
  (512 KiB trigger, newest 1,000, 90-day age, corrupt dropped),
  both processes record (server sites label `web`), doctor tail
  (missing/empty/corrupt honest, read-only), digest period
  counts, dashboard webhook block on the existing
  `/api/system/status` route (routes stay 35) with scope
  labelling (scanner flags separate, not shown;
  `setup_admitted` scanner-only).

- Bundle C (journal CSV export + docs parity):
  `test_v25151_bundle_c.py` + `tests/journal_panel.test.cjs` —
  `?format=csv` on the existing `/api/system/cycles` (routes stay
  35; `format=json`/absent is the unchanged JSON), same
  state/window/limit filters and 400 discipline for
  empty/repeated/unknown format/state/window/limit, states
  verbatim (never upgraded), quote/comma/newline/unicode escaping,
  formula-injection escaping (`= + - @`, tab/CR/LF lead), header
  row, `text/csv` + dated attachment filename, truncation stated
  in `X-Journal-*` headers and a trailing `# truncated:` marker
  row (rows+total read under one filter), panel Download CSV link
  carrying the current filter selection at the 500 cap, and the
  digest/journal window-vocabulary parity sentence in DOCS.

- Bundle D (MetaTrader5 pin installability):
  `test_v25151_bundle_d.py` — pin 5.0.45 → 5.0.6231 with the
  win32 marker kept (5.0.45 has no cp312 wheel; setup is
  Python-3.12-only), honest not-yet-Windows-accepted wording in
  requirements.txt + WINDOWS_MT5_SMOKE.md with the acceptance
  gate unchanged, the used mt5.* surface pinned to the exact
  read-only allowlist (verified present in the 5.0.6231 cp312
  wheel headless; runtime behaviour still smoke-gated), only
  mt5_feed.py imports MetaTrader5, and no order/trade call name
  anywhere in production modules.

## v2.5.152 programme bundles

- Bundle A (hardening + B-I3): `test_v25152_bundle_a.py` +
  `tests/journal_panel.test.cjs` — per-process webhook-history
  prune temp (failed prune leaves none), error-length cap on
  write/read + doctor truncation, bounded tail read with
  truncated flag, crash-torn last line terminated before append;
  parse-correct upper-bounded [since, now] journal/digest windows
  (future/offset/garbage/naive rows excluded from windows, still
  shown unwindowed; summary bound normalised, legacy naive bound
  read as UTC); future-heartbeat cap (>1 day = garbage, reapable)
  in both stores, caps pinned equal; panel future-dated wording.
  L2 MT5 guard recursion + getattr-shape lives in
  `test_v25151_bundle_d.py` (deliberate logged guard change).
- Bundle B (outcome visibility): `test_v25152_bundle_b.py` +
  `tests/webhook_status.test.cjs` — recorded-outcome summary
  (total, by outcome/event/process, corrupt, truncated, latest
  host-only) in the existing `/api/system/status` route under
  `webhook.outcomes` (routes stay 35), scope-labelled
  `scanner_and_web` against the configuration block's
  `web_process_environment`; single-entry device+inode+mtime+size
  cache with short TTL against dashboard polling (unchanged not
  re-read, append seen, replace at the same mtime+size seen via
  the new inode, TTL expiry re-reads, returned copy cannot mutate
  the cache — key narrowed in v2.5.153 Bundle A); failure isolation both ways (missing/corrupt/
  directory/raising history never 500s or hides configuration,
  and vice versa); dashboard panel render with honest empty/
  unavailable states and corrupt/truncated stated; digest
  by-event + latest-in-period + truncated parity with the
  doctor; secret-leak probes (token/query/corrupt-line) across
  payload and digest.
- Bundle C (journal insights + doctor journal check):
  `test_v25152_bundle_c.py` + `tests/journal_panel.test.cjs` —
  cycles JSON total (both filters) + summary.by_state (window
  scope only, state filter ignored, scope labelled; all-time
  includes future/unparseable, windowed excludes them; unknown
  states count as other, never echoed/upgraded), panel summary
  line with honest zero counts, doctor journal check over both
  stores (17 checks: state counts, oldest staged age,
  future/unparseable start-stamp WARN surfacing Bundle A's
  window exclusion; missing = fresh-install PASS creating
  nothing, corrupt/directory = WARN, quoted-path read), digest
  unrecognised-state remainder. Deliberate logged seam change:
  the JSON route reads via recent_cycles_with_summary, so the
  route fakes in test_v25142_fe2_fe6 / test_v25149_bundle_c /
  test_v25150_bundle_a / test_v25150_bundle_c /
  test_v25151_bundle_c patch that seam (and the exact payload
  key set gained total/summary).

- Bundle D (browser-edition polish): `test_v25152_bundle_d.py` —
  honest `<noscript>` (demo needs JavaScript; research-only, no
  trades/signals/execution), meta description, and media-scoped
  light/dark theme-color pinned equal to the style.css `--bg`
  tokens, all inside the already-allowlisted index.html (Pages
  staged set still exactly six files, no inline script, meta-CSP
  unchanged).

## v2.5.153 programme bundles

- Bundle A (hardening sweep + doctor by_event parity):
  `test_v25153_bundle_a.py` — bounded tail read keeps a
  boundary-aligned first line and discards only a genuinely
  partial one; outcome-summary cache key gains device+inode, so
  a replace at the same mtime+size invalidates (residual
  in-place forged-mtime hole is TTL-bounded and documented);
  doctor webhook-history line gains the zero-filled by-event
  breakdown over the same event vocabulary as the dashboard
  summary and the digest (audit F1). The recover_cycles lease
  path was re-read and no defect was found — a live peer's fresh
  heartbeat is never reaped, the future-heartbeat cap is mirrored
  in both stores, and the reap count is the UPDATE's rowcount.

- Bundle B (outcome-history read API + panel list):
  `test_v25153_bundle_b.py` + `tests/webhook_status.test.cjs` —
  bounded GET /api/webhook/outcomes reuses read_history (same
  whitelist/caps, host-only, limit <= 100, newest-first,
  corrupt/truncated disclosed, failure-isolated; routes 35 -> 36,
  the five older route-count assertions updated to 36 in place)
  and the dashboard "recent outcomes" list renders it
  (scope-labelled scanner + web, newest first; malformed payload
  or a single bad record makes the list unavailable, never
  partial; textContent only, never innerHTML).

- Bundle C (journal trends/streaks + cycle retention):
  `test_v25153_bundle_c.py` + `tests/journal_panel.test.cjs` —
  journal_trends() per-window current-vs-prior by_state counts
  for every served window plus the current ready/withheld
  streaks (audit F3; unknown states count as other, future /
  unparseable rows excluded and counted, read-only); bounded
  opt-in retention in both stores (audit F4; default 90d floored
  at the 30d longest served window, only old terminal-state
  parseable rows deleted — a live staged annotation survives the
  prune, as do future-dated and unparseable rows; report states
  deleted/retained/skipped, requested and effective retention,
  and the cutoff); the doctor's journal line gains the oldest
  cycle's age so a prune is observable, and
  --prune-journal-days is the explicit opt-in that runs it in
  both stores (the default doctor run deletes nothing); the
  cycles route carries summary.trends, failure-isolated to null
  (routes stay 36), and the panel renders it via trendLine.
  Deliberate logged seam change: the route fake in
  test_v25152_bundle_c.py now also patches journal_trends.

## v2.5.154 programme bundles

- Bundle A (trends honesty + cost): `test_v25154_bundle_a.py` +
  `tests/journal_panel.test.cjs` — the streak walk is bounded
  to the longest served window (30d; the audit's 100-day-old
  journal probe reports no streak, a run reaching back past
  30d is capped there) with `streak_newest_age_seconds` carried
  so the panel says "Latest run" with its age for a run over a
  day old; the trends read is SQL-prefiltered to 2x the longest
  window (the executed SQL is captured and asserted to carry
  the julianday prefilter) and `excluded` counts only the
  future-dated rows the bounded read sees. Deliberate logged
  seam changes: the v2.5.153 trends test's `excluded`
  expectation moves 2 -> 1 (the unparseable row is outside the
  prefilter) and its panel guard now asserts the "Current run" /
  "Latest run" labels instead of the literal with its colon.

- Bundle B (outcome-history filter + CSV export):
  `test_v25154_bundle_b.py` + `tests/webhook_status.test.cjs`
  — `?event=` on the outcomes route (empty, repeated or
  unknown -> 400; payload echoes the filter, total/count
  describe the matching records only) and `?format=csv`
  following the journal CSV pattern exactly (new
  `outcome_csv.py`: formula-injection escaping, truncation
  headers/marker, unreadable history -> 503, unfaithful record
  -> 422); the panel gains event filter chips (persisted,
  vocabulary-validated) and a CSV download link mirroring the
  selection, and the list validator rejects a payload whose
  event echo mismatches the filter asked for. Deliberate logged
  seam change: the v2.5.153 payload key set gains "event".

- Bundle C (digest parity): `test_v25154_bundle_c.py` — the
  digest gains a trends/streak section from the same
  journal_trends() aggregation the panel renders (same
  excluded-row disclosure; a failed trends read reports the
  section unavailable, never drops the digest) and its by-event
  breakdown is zero-filled over the shared EVENT_VOCABULARY,
  as the doctor does (audit I1). Deliberate logged seam
  change: the v2.5.152 digest tests now assert the zero-filled
  by-event wording.

## v2.5.155 programme bundles

- Bundle A (honesty + cost): `test_v25155_bundle_a.py` +
  `tests/journal_panel.test.cjs` — the cycles route computes
  summary.trends only when asked (`?trends=1`, empty/repeated/
  unknown -> 400, JSON-only) and caches the computed payload
  server-side for one poll interval (30s), so the default poll
  executes no trends query at all (cost regression test on a
  10,000-row journal: two asked polls execute exactly one
  trends query; EXPLAIN QUERY PLAN still reports SCAN, so the
  saving is demand + cache, not an index); the panel asks on a
  slower cadence (every 4th 30s refresh) and keeps the last
  fetched aggregate for up to 5 minutes. The flaky
  arrival-order assertion in `test_v25146_bundle_a.py` now
  asserts the multiset; the excluded-row wording names its
  bounded-read scope ("within the served windows") in the
  panel and the digest; a run with no streak age renders no
  line in the panel and "unavailable" in the digest; the
  streak walk is time-ordered (started_utc DESC, rowid DESC
  tiebreak). Deliberate logged seam changes: the v2.5.152
  route fake resets the trends cache per request and its
  trends assertion asks ?trends=1; the v2.5.153 RouteTrendsTests
  ask ?trends=1 and reset the cache in setUp, and its panel
  wiring test now asserts trendLine(lastTrends) (the panel
  renders the retained aggregate between its slower trends
  fetches); the v2.5.154 digest test asserts the new excluded
  wording; the panel Node tests carry an age on run payloads.
  The filter echo gains "trends", so the v2.5.149 and v2.5.151
  exact-filter assertions expect it, and the v2.5.150 panel
  wiring test expects the four-argument buildCyclesUrl call.

- Bundle B (outcome-history window filter + show-more):
  `test_v25155_bundle_b.py` + `tests/webhook_status.test.cjs`
  — `?window=` (24h/7d/30d, the journal's window discipline:
  inclusive below and at now above, future-dated records in no
  past window; empty, repeated or unknown -> 400) on the
  outcomes route for JSON and CSV, combining with `?event=` and
  `?limit=`; the payload echoes the window and the exact bound
  as `window`/`since_utc` (both null when unwindowed), and
  total/count plus the CSV headers/marker describe the windowed
  matching set in the bounded tail read. The panel gains
  time-window chips (persisted, validated, like the event
  chips) and a "show more" button that fetches limit=100 on
  demand, bounded at the route's 100-row cap (no pagination
  past it); the CSV link mirrors the window and event
  selection. Deliberate logged seam changes: the v2.5.153
  payload-shape test now asserts the `window`/`since_utc`
  keys (both null unwindowed); the v2.5.146 ledger-trigger
  test now asserts the withheld/recovered pair as a multiset
  and picks the recovered payload by event — the same L1
  arrival-order race Bundle A fixed for its sibling test,
  which flaked in this bundle's full-suite run.

- Bundle C (digest/doctor parity): `test_v25155_bundle_c.py` —
  the doctor prints a journal-trends line (per-window totals
  and the ready/withheld run from the shared
  `journal_trends_from_rows()` aggregation, fed by the doctor's
  own read-only --data-dir read; a stale run WARNs as "Latest
  run", a run with no age renders the section unavailable, and
  the excluded count covers the whole journal the doctor reads
  — no "within the served windows" qualifier) and the digest
  shows the ready/withheld split per window from the same
  by-state bucket (a malformed bucket renders the section
  unavailable; an unrecognised state is stated per window,
  never echoed). The doctor stays read-only by default and the
  server's on-demand/cached trends discipline is untouched.
  Deliberate logged seam changes: the v2.5.152 doctor test now
  expects 18 run_checks lines (17 -> 18, the new
  journal-trends line); the v2.5.154 digest test now asserts
  the window split wording instead of the totals-only wording.

## v2.5.156 programme bundles

- Bundle B (outcomes CSV filter attribution): `test_v25156_bundle_b.py`
  — GET /api/webhook/outcomes?format=csv sets X-Outcomes-Event,
  X-Outcomes-Window and X-Outcomes-Since (null filters echoed as
  absent headers, never invented; Since follows Window) and the
  truncation marker names the active filters ("matching outcomes
  for event X in the last 24 hours", omitting absent filters), so
  a saved file records the selection that produced it. The
  journal CSV is untouched. Deliberate logged seam changes: the
  v2.5.154 event-filter CSV test and the v2.5.155 windowed CSV
  test now assert the new marker wording, and the v2.5.154
  row-count assertion counts the data-row shape (the marker now
  names the event too).

- Bundle C (doctor trends split): `test_v25156_bundle_c.py` —
  the doctor's journal-trends line renders the per-window
  ready/withheld split from the same by-state bucket the digest
  renders (same _window_split logic, kept as a local copy so
  doctor_cli stays standalone; 'other' states named per window,
  never echoed), keeping totals/prior/run/age/excluded wording
  and the WARN/PASS posture unchanged. A malformed bucket
  renders the line unavailable, never a zero split. Deliberate
  logged seam changes: the v2.5.155 doctor tests now assert the
  split wording instead of the totals-only wording.

## v2.5.157 programme bundles

- Bundle A (trends parity): `test_v25157_bundle_a.py` —
  the panel trend line renders the per-window ready/withheld
  split from the same by-state bucket the digest and the doctor
  already render (a malformed bucket renders no line), and the
  aggregation reports `streak_broken_by_unknown` — True only
  when the newest row the streak walk sees is in an
  unrecognised state, never folded into `excluded` — so the
  panel, digest and doctor disclose it instead of a bare "No
  current run."; the foreign state is named, never echoed.
  Deliberate logged seam change: the standalone Node suite
  `journal_panel.test.cjs` now builds trend-line payloads with
  the per-window by-state bucket the server sends and asserts
  the split wording (plus two new tests for the split and the
  broken-run disclosure) — Node desktop goes 114 → 116.

- Bundle B (journal CSV attribution): `test_v25157_bundle_b.py`
  — GET /api/system/cycles?format=csv sets X-Journal-State,
  X-Journal-Window and X-Journal-Since (null filters echoed as
  absent headers, never invented; Since follows Window) and the
  truncation marker names the active filters ("matching cycles
  for state X in the last 7 days", omitting absent filters), so
  a saved file records the selection that produced it. The
  mirror of v2.5.156 Bundle B for the outcomes CSV; the
  outcomes CSV and the journal JSON form are untouched.

- Bundle C (CI annotation hygiene): no new test module — the
  three account-switch abort tests in
  `test_v2516_profile_quote_integrity.py` capture stderr around
  the deliberate aborts (`scanner._loop` once,
  `server.scanner_loop` twice via the shared `web_abort`
  helper) and assert no "Traceback" is printed, so the
  expected tracebacks stop surfacing as CI error annotations.
  No production change: the generic handlers' `log.error` +
  `traceback.print_exc()` stay as the operator diagnostic for
  a real mid-scan account switch.

## v2.5.158 programme bundles

- Bundle A (outcomes paging): `test_v25158_bundle_a.py` —
  GET /api/webhook/outcomes takes ?offset= with the same
  strict-ASCII-digits, at-most-once discipline as ?limit=
  (empty, repeated or non-integer is a 400; 0 is a valid
  offset, the first page); recent_outcomes(offset=...) slices
  the list read_history() already holds in memory, the
  payload echoes "offset", "total" stays the matching-in-tail
  count and "count" the page size, and an out-of-range offset
  returns an empty page with the honest total, never a 400.
  The CSV form takes the same offset (X-Outcomes-Offset
  header) and its truncation marker names the slice when
  offset is set ("showing rows 101–200 of 950…"), never a
  bare "showing 100 of 950" on page 2. The panel "Load older
  outcomes" pager offers the next page while offset + count
  < total (Node harness in `webhook_status.test.cjs`).
  Deliberate logged seam changes: the v2.5.153 outcomes
  payload-shape test now expects the "offset" key, and the
  v2.5.155 panel test now expects the offset-carrying
  buildOutcomesUrl call.

- Bundle B (journal paging): `test_v25158_bundle_b.py` —
  GET /api/system/cycles takes ?offset= (JSON + CSV) with the
  same strict-ASCII-digits, at-most-once discipline as ?limit=
  (empty, repeated or non-integer is a 400; 0 is a valid
  offset, the first page); recent_cycles_with_summary(offset=...)
  is OFFSET ? on the same query (a slice of the
  Python-filtered list on the windowed path), newest-first
  order preserved across pages with no row repeated or
  skipped, and "total"/"by_state" stay unpaged. An
  out-of-range offset returns an empty page with the honest
  total, never a 400. The CSV form takes the same offset
  (X-Journal-Offset header) and its truncation marker names
  the slice when offset is set ("showing rows 501–1000 of
  1500…"), never a bare "showing 500 of 1500" on page 2. The
  panel "Load older cycles" pager offers the next page while
  offset + shown < total (Node harness in
  `journal_panel.test.cjs`). Deliberate logged seam changes:
  the route fakes in the v2.5.142/149/150/151/152/153/157
  tests accept the new offset kwarg, the v2.5.149/151 filter
  echo assertions expect "offset": 0, and the v2.5.150 panel
  test expects the offset-carrying buildCyclesUrl call.

## v2.5.159 programme bundles

- Bundle A (journal panel paging honesty): `test_v25159_bundle_a.py` —
  the first "Load older cycles" click expands at offset 0 (a
  superset of the 20-row preview, mirroring the outcomes panel)
  instead of fetching offset 20 and dropping rows 1–20; later
  clicks advance by the rows just shown. summarise() labels
  list[0] "Latest cycle" only when the served page starts at
  offset 0, and "First row on this page" past it; the recovery
  caption is plain on the first page and explicitly page-scoped
  ("On this page — …") past it. Node harness in
  `journal_panel.test.cjs` (summarise offset labels) plus a
  stub-DOM mount test in the bundle file asserting the first
  expanded fetch URL carries limit=500 with no offset.

- Bundle B (CSV truncated honesty): `test_v25159_bundle_b.py` —
  both CSV builders and both CSV routes compute truncated as
  offset + rows < total, so the last page and an empty
  out-of-range page no longer claim a rest that does not exist
  (header "false", no "# truncated:" marker, no "; page with
  ?offset= for the rest" suffix). An empty out-of-range page
  keeps a disclosure line ("# showing no rows (offset N) of
  M …") without promising a rest. The JSON "truncated" field
  on the outcomes payload is tail-scoped, not page-scoped, and
  is unchanged. Deliberate logged seam changes: the v2.5.158
  empty-out-of-range-page marker tests now assert the new
  disclosure line instead of the old truncation marker.

## v2.5.160 programme bundles

- Bundle A (window-bound pin for paged reads): `test_v25160_bundle_a.py` —
  both routes accept the first page's echoed `since_utc` as the
  window bound (strict ISO-8601 parse, at-most-once, 400 on bad,
  and it requires `?window=`), so a record within the
  inter-fetch gap of the boundary can no longer age out between
  page fetches; the upper bound is pinned the same way (until =
  pinned since + the fixed window), and the panels pass the
  first page's `since_utc` back on later page fetches
  (buildCyclesUrl / buildOutcomesUrl carry it past offset 0
  only, and only when it parses; a stub-DOM mount test asserts
  the journal panel's second "Load older cycles" click carries
  it). The JSON `truncated` field is tail-scoped, not
  page-scoped, and is unchanged. Deliberate logged seam
  changes: the v2.5.150 / v2.5.158 journal panel-wiring
  assertions and the v2.5.155 / v2.5.158 outcomes
  panel-wiring assertions now expect the pinned-bound
  argument on the refresh fetch calls; the cycles route passes
  `until_utc` to the journal readers only when a pin is
  active, so older fakes of those readers keep working.

## v2.5.161 programme bundles

- Bundle A (CSV download carries the pin): `test_v25161_bundle_a.py` —
  both panels' CSV download URL builders took only (state|event,
  window), never the active pin, so a download re-resolved the
  window from the request clock at download time (audit's live
  repro: pinned view total 6 at t1, CSV downloaded 8s later
  with 5 rows, the boundary record absent). The builders now
  take the active pin (same guard as the page-fetch builders:
  window set and a parseable stamp — the route 400s a pin
  without a window), and both panels re-point the download link
  once the pin is known from the first-page response, so the
  file covers the same pinned window as the rows on screen.
  Node harness in `journal_panel.test.cjs` /
  `webhook_status.test.cjs` (CSV builder pin cases) plus
  stub-DOM mount tests in the bundle file asserting the
  download href carries `since_utc=<pin>` after the first page
  on both panels (and none when unwindowed), and frozen-clock
  download-after-gap probe tests asserting the pinned CSV
  keeps the boundary record the unpinned one loses. No route
  change — the routes already honoured the pin on CSV. The
  JSON `truncated` field is tail-scoped, not page-scoped, and
  is unchanged; the offset-0 download (a download is the first
  page of the selection) stays deliberate. Deliberate logged
  seam change: the v2.5.155 outcomes panel-wiring assertion
  now expects the pinned-bound argument on the download call.

## v2.5.163 programme bundles

- Bundle A (test suite stops polluting the real webhook history):
  `test_v25163_bundle_a.py` — the dispatch path records every
  outcome in the history JSONL under `webhook_alerts.DATA_DIR`,
  which defaults to the tree's real `data/` dir. The history test
  classes patch `DATA_DIR` to a temp dir, but the dispatch-path
  test classes did not: a suite run wrote ~50 synthetic records
  (closed-port and local-receiver deliveries) into the real
  `data/webhook_outcomes.jsonl` and once fired the 512 KiB prune,
  which kept the newest 1,000 records and dropped ~1,900 —
  including whatever genuine operator history had accumulated
  (audit's live repro: 2,899 records at study start, 1,049
  after one baseline run). The six dispatch-path modules
  (`test_v25142_fe1.py`, `test_v25143_bundle_a.py`,
  `test_v25144_bundle_a.py`, `test_v25146_bundle_a.py`,
  `test_v25150_bundle_d.py`, `test_v25151_bundle_a.py`) now
  patch `webhook_alerts.DATA_DIR` to a temp dir for the whole
  module (`setUpModule`) and wait for the temp history to go
  quiet in `tearDownModule` before lifting the patch, because
  `notify_*` dispatches on a daemon thread and a hanging
  endpoint can still be inside its 5s timeout when the last
  test returns. The bundle file proves the invariant: dispatch
  with `DATA_DIR` patched records into the temp history and
  leaves the real history file byte-identical, and source pins
  assert every dispatch-path module carries the patch. The
  polluted tree file itself was deleted in-cycle (gitignored,
  regenerates on first dispatch) so doctor/digest start from
  the honest empty state. No route, panel, digest or doctor
  behaviour changes — test-only fix.

## v2.5.164 programme bundles

- Bundle A (close the webhook-history escape): the v2.5.163
  quiet-wait leaked — a delivery to a hanging endpoint times
  out after 5s, outlives the 0.3s quiet window, and records
  into the real file once the patch lifts (audit L1 — one
  synthetic `cycle_recovered` / failed / TimeoutError record
  escaped during a full baseline run). The six dispatch-path
  modules (`test_v25142_fe1.py`, `test_v25143_bundle_a.py`,
  `test_v25144_bundle_a.py`, `test_v25146_bundle_a.py`,
  `test_v25150_bundle_d.py`, `test_v25151_bundle_a.py`) now
  join every live `webhook-alert` delivery thread in
  `tearDownModule` (shared 8s deadline, past the 5s delivery
  timeout) before lifting the `DATA_DIR` patch, and
  `test_v25151_bundle_b.py` (per-test patcher, no hang test)
  carries the same join as a safety net. The v2.5.163
  regression file proves the hang shape too: notify to a
  hanging receiver, close only after the delivery thread has
  connected, join the thread, lift the patch, and assert the
  record lands in the temp history while the real file is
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
  docstring promises. `test_v25164_bundle_b.py` proves both at
  the subprocess level (exit 1, no Traceback on stderr, file
  byte-identical) and guards the honest-empty summary on a
  missing DB and the clean missing-snapshot refusal.

- Bundle C (tooling currency: ruff 0.17.7 → 0.17.8): the
  first pinned-dependency drift in the series, verified clean
  on both trees with 0.17.8 before the bump. Pin in
  `requirements-dev.txt`, both pin-enforcement tests, and the
  local venv; CI installs ruff from `requirements-dev.txt`,
  so no workflow change is needed.

## v2.5.165 programme bundles

- Bundle A (snapshot_cli corrupt-input guidance, all shapes):
  the v2.5.164 Bundle B fix caught only ValueError from
  `restore_data_dir` in `cmd_restore`, and three further
  corrupt-input shapes escaped it as raw tracebacks (audit
  L1, all live-reproduced, all failing closed — exit 1, live
  data untouched). `_verify_manifest` now validates manifest
  shape and raises ValueError for a non-dict manifest or a
  non-dict `files` value; `_db_schema_version` and
  `_backup_db` convert `sqlite3.DatabaseError` into the
  library's ValueError refusal; `cmd_create` prints a
  one-line refusal and removes the partial snapshot dir on
  failure; `cmd_list` reports an unknown schema version
  instead of tracebacking on a corrupt snapshot database.
  `test_v25165_bundle_a.py` proves all three shapes at the
  subprocess level (exit 1, no Traceback on stderr, live
  data byte-identical, no snapshot dir left behind on shape
  3) and guards the healthy create path and the list path.

- Bundle B (upload-pages-artifact v5.0.0 → v5.0.1): the only
  Actions drift in the series (other five at latest, exact
  pins). v5.0.1 is a macOS test fix plus internal dependency
  bumps — no functional change for the Linux Pages deploy.
  One-line pin in `.github/workflows/pages.yml`, verified by
  the fresh Pages run the push triggers.

## v2.5.166 programme bundles

- Bundle A (snapshot name + manifest filename validation):
  `cmd_create` used `--name` as a raw path component, so
  "../evil-snap" landed in the data dir itself and an absolute
  name landed anywhere on disk, invisible to list/restore
  (audit L1, all three shapes live-reproduced); `_verify_manifest`
  validated manifest shape (v2.5.165) but not filenames, so a
  hand-crafted "../../escape.txt" with a matching hash passed
  the hash check and restore failed at the staged temp write
  with a raw FileNotFoundError traceback — failing closed, so
  the defect was the traceback, not a write (audit L2).
  `_validate_snapshot_name` in `snapshot_cli.py` rejects
  separators, absolute paths and "." / ".." with the guided
  refusal; `_verify_manifest` in `data_snapshot.py` rejects
  any unsafe filename the same way. `test_v25166_bundle_a.py`
  proves all shapes at the subprocess level (exit 1, no
  Traceback on stderr, nothing created or written outside
  snapshots/, live data byte-identical) and guards the healthy
  create and restore paths.

- Bundle B (digest output write guidance): `digest_cli.main()`
  called `mkdir` / `write_text` with no error handling, so an
  unwritable `--output` path printed a raw traceback (audit
  L3, both shapes live-reproduced). `main()` now catches
  `OSError` around the mkdir/write and prints a clean one-line
  refusal naming the path, exit 1. `test_v25166_bundle_b.py`
  proves both shapes at the subprocess level and guards the
  healthy --output to a fresh subdirectory.

## v2.5.167 programme bundles

- Bundle A (research-CLI corrupt-input guidance):
  `tick_replay_cli.main()` had no error handling around
  `load_ticks` / `pd.Timestamp` / the replay call, so every
  corrupt-input shape — garbage bytes (UnicodeDecodeError),
  wrong headers, wrong column count, non-numeric bid, missing
  file, bad `--entry-not-before` — printed a raw traceback
  (audit L1, all six shapes live-reproduced); `main()` now
  catches `ValueError` + `OSError` around the load/replay and
  prints a clean one-line refusal naming the input file, exit 1,
  nothing written, while the output write stays outside the
  catch so a write failure still surfaces (test_v2536 asserts
  PermissionError). `fib_fvg_research_cli.main()` called
  `pd.read_csv` with no error handling, so garbage bytes and a
  missing file tracebacked (audit L2); it now catches `OSError`
  + `ValueError` around `read_csv` with the same clean refusal.
  `test_v25167_bundle_a.py` proves all eight shapes at the
  subprocess level and guards the healthy replay, the healthy
  research run and the pre-existing missing-columns refusal.

- Bundle B (snapshot_cli degraded-input guidance):
  `cmd_create` caught only `ValueError` around
  `snapshot_data_dir`, so a `--data-dir` pointing at a file
  raised a raw `NotADirectoryError` from the mkdir inside
  (audit L3); `OSError` joins the catch with the same guided
  refusal, exit 1, no snapshot created, and the partial-dir
  cleanup is safe because `dest` was never created. `cmd_list`
  did `json.loads` + `manifest.get` with no guard, so one
  corrupt manifest — garbage JSON or a JSON list — failed the
  whole list with a raw traceback (audit L4); an unparseable or
  non-dict manifest is now listed with unknown metadata
  (`created_utc` null, `files` [], `schema_version` null) and a
  non-dict `files` lists with unknown files, so one bad snapshot
  can no longer fail the list. `test_v25167_bundle_b.py` proves
  all shapes at the subprocess level and guards the healthy
  create and list.


## v2.5.168 programme bundles

- Bundle A (tick_replay output-write guidance): `main()` caught
  `ValueError` + `OSError` around load/replay (v2.5.167) but the
  output write stayed outside the catch on purpose, so `--output`
  to an unwritable path — under an existing file
  (`FileExistsError` from `mkdir`), under `/proc`
  (`FileNotFoundError`), or a blocked atomic commit
  (`PermissionError`) — printed a raw traceback (audit L1, all
  shapes live-reproduced), exit 1, nothing written. `main()` now
  catches `OSError` around `mkdir` + the atomic write and prints
  a clean one-line refusal naming the output path, exit 1. The
  v2.5.167 deliberate-surfacing rationale is superseded: the
  refusal surfaces the failure just as honestly, and it is what
  the project's own standard now requires everywhere else.
  `test_v2536_tick_integrity.py`'s blocked-commit expectation is
  updated alongside — it asserted `main()` *raises*
  `PermissionError`, which encoded the traceback behaviour; it
  now asserts exit 1 with a clean refusal and the old result
  file byte-identical. `test_v25168_bundle_a.py` proves both
  unwritable-output shapes at the subprocess level and guards
  the healthy output.

- Bundle B (fib_fvg remaining traceback shapes): `main()`
  wrapped only `pd.read_csv` (v2.5.167 L2), so three further
  shapes escaped with a raw traceback (audit L2, all shapes
  live-reproduced), exit 1: duplicate / non-chronological
  timestamps (`ValueError` from `_validated_frame` via
  `backtest_fvg_timeframe`), one garbage timestamp string in
  the time column (`ValueError` from `pd.to_datetime`), and an
  unwritable `--output` (`FileExistsError` from `mkdir`).
  `main()` now catches `ValueError` around the `to_datetime`
  conversion and the backtest call (clean refusal naming the
  input file) and `OSError` around `mkdir` + `write_text`
  (clean refusal naming the output path), exit 1, nothing
  written. `test_v25168_bundle_b.py` proves all five shapes at
  the subprocess level and guards the healthy research run.

## v2.5.169 programme bundles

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
  `test_v25169_bundle_a.py` proves both shapes for both CLIs at
  the subprocess level and guards the healthy outputs.

- Bundle B (backtest.py CLI argument validation): the `__main__`
  block passed parsed args straight through to `run_backtest`
  with no guard, so `--bars 5` / `--minconf 200` / `--risk -1` /
  `--balance 0` all exited 1 with a raw `ValueError` traceback
  from inside `run_backtest` (`_backtest_integer` /
  `_backtest_confidence` / `_runner_settings`; audit L3, all
  shapes live-reproduced). The validation messages themselves
  are good — they just need the clean-refusal delivery: the
  `__main__` block now catches `ValueError` and prints a
  one-line refusal (`backtest: <exc>`), exit 1, matching the
  one-line refusal style the other CLIs use. Exit 1 (not
  `parser.error` exit 2) because the refusal is a runtime
  validation failure, not an argparse usage error.
  `test_v25169_bundle_b.py` proves all four shapes at the
  subprocess level and guards the healthy `--bars 200` run.

## v2.5.170 programme bundles

- Bundle A (snapshot list degraded-input guidance):
  `snapshot_cli.py cmd_list()` guarded the manifest read
  (v2.5.167 L4: an unparseable manifest lists with unknown
  metadata) but the directory iteration itself was unguarded —
  `if root.exists():` is true when `snapshots/` is a *file*,
  and `root.iterdir()` then raised a raw `NotADirectoryError`
  traceback (audit L1, live-reproduced), exit 1. The sibling
  shapes are all clean — `create` with `snapshots/` as a file
  refuses cleanly, `restore` says "No such snapshot", and
  `list` with `--data-dir` a file returns `{"snapshots": []}`
  exit 0 — so this is a one-line gap: iterate only when the
  root is a directory, and a file-valued snapshots root lists
  as empty, matching the missing-dir shape.
  `test_v25170_bundle_a.py` proves the file-root shape at the
  subprocess level and guards the data-dir-a-file shape and
  the healthy list.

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
  directories. `test_v25170_bundle_b.py` proves all three
  shapes at the subprocess level and guards the healthy build.

## v2.5.171 programme bundles

- Bundle A (scanner CLI argument validation):
  `scanner.py parse_args()` took `--interval`, `--minconf`,
  `--mingrade`, `--cooldown`, `--bars`, `--risk-pct`,
  `--max-spread`, `--max-daily-loss-pct`, `--symbol` and `--tfs`
  with no range or shape check, and `__main__` caught only
  `sqlite3.DatabaseError` around `XAUUSDScanner(...).start()`.
  The downstream validators raise good `ValueError`s, so on a
  Windows machine with MT5 present an out-of-range flag
  surfaced as a raw `ValueError` traceback (audit L1, all
  shapes live-reproduced in-process; the Windows end-to-end
  traceback is code-verified, not live-run, since the
  MT5-missing gate masks it here). `--interval 0` / `-5` and
  `--tfs ""` have no validator anywhere at all. The fix
  validates at the boundary, in `parse_args()` itself, with
  argparse `type=` validators (exit 2, usage error) — the same
  shape `parse_args` already uses for `--webhook-url` /
  `--webhook-events` — so the refusal is identical on Windows
  and on this box. Bounds mirror the downstream validators:
  risk_pct and max_daily_loss_pct are (0, 100], min_confidence
  is [0, 100], max_spread is >= 0, cooldown / bars / interval
  are positive integers. The validators are closures defined
  inside `parse_args` so the standalone-exec harness
  (test_v2516) keeps working. `test_v25171_bundle_a.py` proves
  all fourteen shapes at the subprocess level and guards the
  healthy args reaching the MT5 gate.

- Bundle B (ledger wrong-schema guidance):
  `TradeLedger._check_initial_schema` deliberately raises
  `RuntimeError` for a newer schema and for a research
  database, but `ledger_cli.main()` caught only
  `sqlite3.DatabaseError`, so all four commands tracebacked
  identically, exit 1, on a valid SQLite DB with the wrong
  schema (audit L2, all four commands live-reproduced). The
  research-DB guard raises the same way. `RuntimeError` now
  joins the catch and the shared recovery guidance carries the
  message, exit 1, file untouched. `test_v25171_bundle_b.py`
  proves both refusal shapes at the subprocess level across
  all four commands and guards the healthy ledger.

- Bundle C (snapshot name length guidance):
  `_validate_snapshot_name` rejected separators, absolute paths
  and "." / "..", but not length, so a 300-char `--name` raised
  `OSError: [Errno 36] File name too long` from the unguarded
  `Path.exists()` calls in `cmd_create` and `_resolve_snapshot`
  (audit L3, both `create` and `restore` live-reproduced). A
  255-byte name creates cleanly, so the boundary is the
  filesystem's 255-byte filename limit. The validator now
  rejects a name whose UTF-8 byte length exceeds 255 with the
  same `ValueError` the separator check raises; `restore`
  validates bare names through it before resolving (a path
  argument still resolves as-is, with its own `OSError`
  guided). `test_v25171_bundle_c.py` proves both refusals at
  the subprocess level, pins the UTF-8 byte length, and guards
  the 255-byte create and restore by path.

## v2.5.172 programme bundles

- Bundle A (fix the v2.5.171 Bundle A test path, test-only):
  v2.5.171 shipped with CI red — a test bug, not a product
  bug. `tests/test_v25171_bundle_a.py:35` hard-coded
  `VENV = Path("/home/hatch/.xau-venv/bin/python")` and every
  one of its 12 subprocess tests invoked that path. On the
  GitHub runner the path does not exist, so CI #45 tag
  (`51452670704`) and #46 main (`51452670886`) both failed in
  the python job only (node green), 12 errors, all in
  `ScannerCliValidationTests` with `FileNotFoundError`, while
  the local gate stayed green only because the venv exists on
  this box. No other test file hard-codes a machine path
  (verified by grep). The fix uses `sys.executable` — the
  interpreter running the suite, on every machine. The tag
  v2.5.171 move, zip rebuild and release-asset update are the
  publish step's job; the v2.5.172 tag sits on the tree that
  includes this fix, so the new tag's CI run is the green one.

- Bundle B (snapshot create file-valued dest guidance):
  `snapshot_cli.py cmd_create()` guards the name (v2.5.166 L1,
  v2.5.171 L3) and the library call (v2.5.165 L1, v2.5.167 L3),
  but the pre-flight inventory ran outside any try:
  `dest.exists()` is true when `snapshots/<name>` is a regular
  file, and `dest.iterdir()` then raised a raw
  `NotADirectoryError` traceback (audit L1, live-reproduced),
  exit 1. Every sibling shape is already clean, so this is a
  one-line gap: iterate only when the destination is a
  directory. A file-valued dest falls through to
  `snapshot_data_dir`, whose own `iterdir` raises
  `NotADirectoryError` — an OSError the existing catch already
  guides into "Snapshot create refused", exit 1, nothing
  created. `test_v25172_bundle_b.py` proves the refusal at the
  subprocess level and guards the non-empty-dir refusal and
  the healthy create.

- Bundle C (research_backtest numeric/control validation):
  `research_backtest.py main()` guards the input load (exit 2
  via `parser.error`) and the output write (v2.5.169 L1), but
  `BacktestConfig` construction and the walk-forward /
  single-run execution sat outside any catch — and
  `BacktestConfig` itself is a plain dataclass with no
  validation; the checks live in `_validated_config`
  (`event_backtester.py`) and `real_number`
  (`research_geometry.py`). `--spread nan` / `-1`,
  `--slippage inf`, `--commission -1`,
  `--walk-forward --train-bars -1` and `--walk-forward
  --selection-validation-fraction 2` all exited 1 with a raw
  `ValueError` traceback (audit L2, all six shapes
  live-reproduced), nothing written. The config construction
  and run are now wrapped in a `ValueError` catch printing
  `research_backtest: <message>`, exit 1 — the same class as
  the v2.5.169 B `backtest.py` precedent. In single-run mode
  the walk controls are inert (provenance only), so only the
  walk-forward shapes traceback. `test_v25172_bundle_c.py`
  proves all six refusals at the subprocess level (synthetic
  700-bar cadence-correct M15 OHLC fixture) and guards the
  healthy run.

- Bundle D (Chart.js 4.6.3 → 4.6.4 vendored bump):
  Chart.js 4.6.4 released 2026-12-24 11:44 UTC, bugfix +
  performance patch only, no security fix in the notes. The
  vendored `dist/chart.umd.js` was replaced with the
  registry-verified file (tarball `dist.integrity` sha512 and
  `dist.shasum` both match the registry metadata for
  `chart.js@4.6.4`): 225,793 bytes, SHA-256
  `00b420295b61f4b3828c7fa0cce0498028597240923b3576d34242ae5a752fb4`.
  `tests/test_v25150_bundle_b.py` pins updated (size/hash/
  version) and the Node-load API surface is unchanged in
  4.6.4. Licence file replaced with the 4.6.4 package's
  LICENSE.md, headed "Chart.js 4.6.4". Provenance in
  `browser_edition/VENDOR.md` and `THIRD_PARTY_NOTICES.md`.

## v2.5.173 programme bundles

- Bundle A (digest period overflow guidance):
  `digest_cli.py main()` guards the period parse with `except
  ValueError`, but `parse_period` builds a `timedelta` from the
  amount and `timedelta` raises `OverflowError`, not
  `ValueError`, past its range — and even the maximum
  `timedelta` overflows when `collect()` resolves the window
  against the current date (`999999999d` is a legal
  `timedelta`, now minus it is past `datetime.min`).
  `999999999999999999999d`, `1000000000d`, `999999999d` and
  `999999999999999999999h` all exited 1 with a raw
  `OverflowError` traceback (audit L1, all four shapes
  live-reproduced), nothing written. The fix converts both
  `OverflowError` shapes inside `parse_period` into the
  `ValueError` the caller already turns into the exit-2 usage
  refusal, naming the period — the
  `gold_intelligence._age_window` precedent.
  `test_v25173_bundle_a.py` proves all four refusals at the
  subprocess level
  and guards `--period 0d` (still exit 2) and `--period
  100000d` (still exit 0).

- Bundle B (doctor port range + prune retention hardening):
  `doctor_cli.py check_port()` binds `127.0.0.1:<port>` and
  catches only `OSError` (the in-use shape -> WARN), so
  `--port -1`, `65536` and `999999` raised a raw `OverflowError`
  from `bind()` after the other 17 checks had already printed
  (audit L2, all three shapes live-reproduced). The fix
  validates 0–65535 at the boundary in `main()` (exit 2, the
  same shape as `--port abc`). The prune failure line also
  named the store instead of the flag value:
  `--prune-journal-days 999999999999999999999` failed closed
  with an honest line and nothing deleted, but said "research
  journal unavailable" without ever naming the out-of-range
  value (audit I7); both stores' failure lines now name the
  requested retention. `test_v25173_bundle_b.py` proves the
  three port refusals and the huge-prune message at the
  subprocess level and guards `--port abc`, `--port 0` /
  `5000` and the ordinary 90-day prune.

- Bundle C (snapshot restore manifest read guidance):
  `cmd_restore()` (`snapshot_cli.py`) catches only `ValueError`
  from `restore_data_dir`, but `_verify_manifest()`
  (`data_snapshot.py`) read files without guarding `OSError`:
  the manifest read and the per-file hash open both assumed a
  regular file. A snapshot whose `manifest.json` is a directory,
  or whose manifest lists a directory as a file, escaped as a
  raw `IsADirectoryError` traceback (audit L3, both shapes
  live-reproduced), exit 1, live data untouched. The fix catches
  `OSError` in `_verify_manifest` into the library's
  `ValueError` refusal contract — the same contract
  `_backup_db` and `_db_schema_version` already keep — so
  restore refuses guided ("Restore refused: ...", exit 1) and
  any future caller of `restore_data_dir` is protected too.
  `test_v25173_bundle_c.py` proves both directory refusals at
  the subprocess level (and that the live data dir holds only
  the runtime lease file and `snapshots/` afterwards) and guards
  the int-hash and missing-file refusals and the healthy restore.

## v2.5.174 programme bundles

- Bundle A (dependency refresh): flask-cors 6.0.5 → 6.1.0 fixes
  CVE-2026-160572 (whole-origin regex matching): regex origins
  now require a full match against the entire Origin header
  instead of a prefix match, so look-alike suffix domains are
  no longer accepted. This project passes operator-supplied
  $XAUUSD_CORS_ORIGINS strings to CORS() in server.py:109-116,
  and flask-cors compiles regex-like strings — so an operator
  who enabled CORS with an unanchored origin (e.g.
  r"https?://example\.com") was prefix-matched:
  https://example.com.evil.test was accepted as a cross-origin
  caller (audit L1, live-reproduced on 6.0.5 — the evil origin
  was echoed back in Access-Control-Allow-Origin — and refused
  on 6.1.0). The default is safe (the variable is empty, CORS
  stays off), hence Low, not Medium. Plain string origins are
  literals in both versions and were never affected. numpy
  2.5.5 → 2.6.0, the first minor since the pinned 2.5.5;
  it postdates pandas 3.1.2 / scipy 1.18.1, so the bump is
  proven by the full gate rather than assumed. Pin surfaces
  updated everywhere they are named (requirements.txt and the
  two pinned test surfaces). `test_v25174_bundle_a.py` proves
  the full-match behaviour at the test-client level (exact
  origin accepted, both look-alike suffix domains refused,
  unrelated origin refused, literal origins still exact) plus
  the pin assertions and numpy sanity checks.

## v2.5.175 programme bundles

- Bundle A (research_backtest --help guidance): the bare 90%
  in the help string at research_backtest.py:100 broke argparse's
  % expansion, so --help exited 1 with a raw TypeError traceback
  (TypeError: %o format: an integer is required, not dict) before
  printing anything — the only bare-% help string in the tree.
  Fix: 90%%, the scanner.py:1158 precedent.
  `test_v25175_bundle_a.py` proves --help and -h exit 0 and
  print the usage (2 subprocess tests, both failed pre-fix).
- Bundle B (Chart.js 4.6.4 → 4.6.5 vendored bump): registry-
  verified before swapping (tarball sha512 integrity + shasum
  both match): 232,751 bytes, SHA-256
  51c7d79f7ab6cd5d8e1303729f05fef01beaeabef1806b55b3fc545308cdf2b8.
  Guard pins updated in the existing `test_v25150_bundle_b.py`
  (size/hash/version) and the Node-load API surface is unchanged.
  Licence file replaced with the 4.6.5 package LICENSE.md.
  The 4.6.5 package declares "type": "module", so requiring its
  dist/chart.umd.js from inside the extracted package scope
  loads it as ESM; the vendored copy loads as CommonJS, as the
  guard test proves.

## Consolidation status (updated v2.5.138, T6)

The per-release file layout is largely KEPT: files are grouped by the
subsystem sections above, and sibling imports between test modules
make wholesale physical moves risky. v2.5.138 started the physical
consolidation the v2.5.137 note deferred:

- `tests/fixtures/` package created; the shared `signal`/`trade`
  builders live in `tests/fixtures/trade_builders.py`. New shared
  helpers go there, not in test modules.
- First subsystem merge done: the analytics-contract + history-cohort
  pair is now `test_analytics_contracts.py` (14 tests, none lost).

## Consolidation status (updated v2.5.139, T5)

Second tranche — the cross-test builder imports named in the
v2.5.139 audit moved into the fixtures package (203 test modules
remain; no test file was deleted and no assertion was dropped):

- `tests/fixtures/signal_builders.py` (new): `setup` (from
  test_v2524_web_resolution), `pattern`/`SPEC` (from
  test_risk_manager), `pattern_sample` (test_v2517's `sample`),
  `live_sample` (test_v2527's `sample`). Origin modules re-export
  the historical names; eight leaf importers now import from the
  fixtures package directly.
- `tests/fixtures/server_harness.py` (new): `node_from`/`run_nodes`
  (from test_v2517_startup_hotfix, re-exported there — one suite
  patches `run_nodes` through that module and depends on call-time
  module resolution, which the re-export preserves).
- Remaining cross-test imports, by design: the
  `PublicationEndpointTests` harness class and `scope_packets`
  helpers are still imported from their per-release modules, and
  the merge_scope scope-builder remains the shared exec harness.
  (At the time, the plan was to move harness classes next and retire
  the re-export shims incrementally; that plan is CLOSED by the
  v2.5.140 consolidation decision at the top of this file — the
  shims and imports stay as they are, permanently.)
- Per-file timing: `tests/timing_report.py` runs every module in a
  subprocess and prints a slowest-first table (kept as a diagnostic
  tool; no longer a merge-targeting tool).
- The rest of the per-release files stay as the historical
  regression record for their release.

## Consolidation status (v2.5.137 Step 5b — bounded, superseded above)

The per-release file layout is KEPT: files are grouped by the
subsystem sections above, and sibling imports between test modules
(e.g. `from test_history_cohort_revision import trade`,
`import test_v2517_startup_hotfix as fixtures`) make physical moves
risky for zero behavioural gain. What was consolidated instead:

- Exec-scope assembly: `tests/scope_builder.py` is the single source
  for the logging names the 17 exec-harness files need (Step 4a);
  the shared `run_nodes` helper and the v2516/v2525/v2528 sites use it.
- Remaining scatter is documented, not hidden: ~190 per-release files
  stay as the historical regression record for their release. (The
  physical merge once contemplated here is NOT planned; the layout
  was accepted as permanent by the v2.5.140 decision, top of file.)
- `test_v25137_step5_verification.py` — Step 5: patterns package
  structure/surface/scan_all, consolidation documentation.
