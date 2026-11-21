# Analytics contract and refresh integrity revision

Build revision: `analytics-contract-integrity-2026-11-v1` · Desktop version: 2.5.135

## Scope and safety

This is the complete project, including the separate browser edition. This revision changes the desktop research database analytics and dashboard; it does not enable trade execution. Research only: signals, grades, statistics and simulated outcomes are not trading advice or proof of profitability. The web scanner does not apply the standalone scanner's economic-calendar gate; check events independently.

## Changes

- The web stored-outcomes response identifies its contract as `stored-outcomes-v1`, including empty responses. The dashboard rejects missing/unsupported contract versions and validates key consistency rules: resolved wins plus losses, win rates within display-rounding tolerance, strategy/timeframe totals and wins, strategy losses, cohort totals/duplicate identities, recent-outcome count and partial win/loss counts, and documented 50-row/200-point limits. Comparable cohort grade counts must sum to their cohort; unverified cohorts do not expose grades. Invalid responses are shown as unavailable, not as an empty or zero result. The setup-card history uses the same classifier before its separate identity and freshness checks.
- These are consistency checks, not source authentication, a full mathematical audit of every aggregate, proof of continuous quote coverage, or verification of past results. Unknown/legacy outcomes remain historical and are not rewritten. Some damaged or incompatible legacy records or custom responses may now be withheld instead of displayed.
- The stored-outcomes loader exposes an invalidation operation that aborts the in-flight read and advances its generation. The existing clear helper hides previous results before attempting a clear and requests a new snapshot afterward; late successes and errors from an older read cannot replace the new state. On a failed or uncertain clear it asks for a new read rather than claiming success. The existing clear helper is not exposed by a visible button in this build. The panel refreshes while active approximately every 30 seconds; an external change is not automatically known between reads and can race an in-flight read. Snapshot timestamps and the refresh limitation are displayed.
- Average win/loss is `null` when the corresponding group is empty; expectancy is calculated directly as total R divided by completed observations. The UI says “Not available — No wins observed” rather than presenting a fabricated zero average. Zero is still a valid actual rounded value when observations exist. Profit factor remains undefined when no loss magnitude is recorded.
- The outcomes warning now states that quote coverage and gaps are unmeasured and that a recorded boundary may not be the first market crossing. Timestamp and sample count are more visible. Win-rate/profit-factor and breakdown rates use neutral styling rather than traffic-light verdict thresholds. The timeframe breakdown renders all returned keys safely and provides an unavailable state when empty. The cumulative-R chart renders without animation; it remains a firing-order research curve, not account equity or execution results.

## Upgrade and compatibility

Back up the project and research database before upgrading. No database schema migration or historical-row rewrite is introduced. The prior schema-v5 migration and backup requirements still apply.

`/api/db/backtest` now includes `analytics_contract` for ready and empty results. `avg_win_r` and `avg_loss_r` can be JSON `null` instead of a numeric zero when their group has no observations. API consumers and custom producers must handle null and provide a complete consistent v1 response, including its documented truncation lengths. A new dashboard connected to an older or custom response without this contract will withhold it as unavailable. Stored export analytics are affected too; the outer export format remains unchanged and old exports are not rewritten. Consumers must check compatibility rather than assume old semantics. Current SHA-256 manifests verify package contents but are not signed provenance.

## Validation performed

- Linux Python suite: 4,219 tests passed with `PYTHONPATH=/data/xau_testdeps:tests python -m unittest discover -s tests`. The seven new contract-regression methods cover all-win/all-loss averages, counts and rate inconsistencies, realistic producer packets and list limits, empty states, invalidation, and late success/failure. They contain multiple edge-case subtests.
- Synthetic local Chromium checks passed at 320, 390 and 1280 pixels in light and dark themes: normal, empty, inconsistent and all-loss snapshots; no-win label; a delayed pre-clear response; setup-history behavior, cohort presentation, keyboard-accessible chart values, theme change and overflow checks. Screenshots under `validation_previews/analytics_contract_integrity` use mock data, not live prices or performance.
- Previous targeted setup/analytics parity and selection/duplicate-scoring browser checks also passed. Older Node stored-outcomes and four setup browser scripts remain unmigrated and were not run. Prior Python deprecation warnings remain. These checks are not a comprehensive accessibility audit or production acceptance.

## Remaining limitations

- **Quote-coverage policy is not implemented.** The resolver still uses sampled bid/ask crossings, can expire an observation with no quotes, and cannot prove what happened in gaps. No gap threshold, new coverage state, or retrospective reclassification has been introduced. Design and version a coverage policy separately, with explicit treatment of restarts, closures, retention, gaps and legacy records.
- Full cross-file transactional recovery, journaling and crash-injection testing remain outstanding. Writes can occur before cycle publication. The project does not guarantee crash-safe recovery.
- Summary and strategy results can mix policies/methods; grade cohorts do not establish statistical independence or validation. Existing interval and sample heuristics do not prove predictive power. Automatic grade-A notifications remain once per name/timeframe/direction per page load.
- No dependency lock, offline saved-report viewer, production load benchmark, complete screen-reader audit, Windows/MT5/live-broker acceptance, or predictive-performance validation was added. Test target environments in shadow mode; no guarantees of fills, data accuracy or profitability are made.
