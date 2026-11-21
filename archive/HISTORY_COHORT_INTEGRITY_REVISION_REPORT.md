# History and cohort integrity revision

Build revision: `history-cohort-integrity-2026-11-v1` · Desktop version: 2.5.135

## Scope and safety

This is the complete project, including the separate browser edition. The changes below concern the desktop research dashboard and its backend. Research only: execution remains disabled. The web scanner does not apply the standalone scanner's economic-calendar gate; check events independently. No results, signals, scores, grades, targets or historical statistics are trading advice or verified probabilities of profit.

## Changes

- Backend setup persistence now rejects an entire timeframe's candidates when any directional observation in that timeframe has missing, malformed or out-of-range confidence. Other valid timeframes can still be saved. This aligns this particular validation criterion with the web setup display; it does not make their complete selection and filtering rules identical. Risk/reward selection also uses finite numeric values.
- Stored strategy history on setup cards is invalidated at request start, on empty or failed responses, and when this tab clears history. Overlapping responses cannot overwrite newer requests. Display requires a recent snapshot and a fresh live state with matching verified-current-process account identity and symbol. The source, snapshot time and applicable history-wide policy/method cohort counts are displayed, and stale or unverified data is not presented as current. These consistency checks do not authenticate the underlying feed.
- History refresh runs approximately every 120 seconds, requests time out after 6 seconds, and cached results expire after 150 seconds. A change made externally may remain unknown until the next refresh or expiry; this is not real-time synchronization. Exact canonical strategy-group mapping replaces fuzzy substring matching, but a group can still combine multiple patterns and historical methods.
- Historical grade statistics are partitioned by scoring policy and resolution method. Only the recognized `exclusive-matching-v2` / `sampled_bid_ask` cohort exposes grade-level figures; unknown or legacy cohorts are counted but their grade breakdown is hidden. Same-policy/method grouping alone does not establish independent observations, comparability, accuracy or predictive performance. Overall and strategy totals can still mix cohorts; setup cards disclose history-wide cohort counts, which are not strategy-specific.
- The cumulative observed-R chart and maximum decline are labeled as firing-order measures, not account equity or resolution-order results. The last up to 200 displayed points include cumulative totals from earlier observations. The text alternative exposes displayed values; its times are truncated to minutes and legacy time sources may differ. Charts use theme-aware colors and larger labels. Strategy rows use observation counts instead of prescriptive verdicts.
- Setup cards now label their research levels, show the full H1 decision timestamp in the visible text, and distinguish unavailable or unverified history from zero outcomes.

## Compatibility and upgrade

Back up your research database and project before upgrading. This revision does not change the database schema or rewrite historical rows. Prior migrations and their safeguards still apply. Old scoring policies, outcome methods and records remain historical; they are not retroactively validated.

The analytics response adds `research_state`, `grade_cohorts`, and `curve_order`. The legacy `by_grade` aggregate is populated only when all resolved data belong to one eligible known cohort; it is empty for mixed or unverified cohorts. API clients that expected a mixed aggregate must adapt to `grade_cohorts` and handle unavailable or empty values. Existing overall and strategy aggregates are not filtered to this cohort. Consumers should not treat a build revision or account matching as a signature or proof of source authenticity.

Start with the root `START_HERE.md`, then the desktop `README.md` and the applicable setup guide. Previous revision reports and checksums inside older documentation are historical; the current root and desktop SHA-256 manifests describe this bundle. SHA-256 checksums detect accidental changes but are not a signed release.

## Validation performed

- Linux Python regression suite: 4,212 tests passed (`PYTHONPATH=/data/xau_testdeps:tests python -m unittest discover -s tests`). Seven targeted new tests cover confidence validation, timeframe isolation and policy/method cohorts.
- Synthetic Chromium checks: history cache refresh, empty/error/malformed states, overlapping requests, identity mismatch, expiry, exact matching, cohort display and chart theme response; mobile (390 px) and desktop (1280 px), light and dark. The setup/analytics integrity browser checks and selection/duplicate-scoring checks also passed. Captures in `validation_previews/history_cohort_integrity` use mock data, not live prices or results.
- Some older Node browser scripts remain unmigrated, including the old stored-outcomes fixture and four setup tests; they were not run in this environment. Passing the above checks does not establish full browser or production coverage. Python emitted existing pandas deprecation warnings.

## Remaining work and limitations

- Durable cross-file crash recovery and atomic publication across tracker/database/files are not implemented. Failed cycles may leave side effects. Design and fault-injection testing are needed before claiming crash-safe recovery.
- Grade-A alerts remain scoped once per name/timeframe/direction per page load, not per distinct event. An event-ID-based alert design remains optional future work.
- No standalone offline saved-report viewer or dependency lock was added in this revision.
- Windows, a live broker feed and MetaTrader 5 were not tested here; perform target-environment acceptance in shadow mode. Synthetic tests do not validate market data, historical outcome methodology, predictive performance, fills, slippage or profitability. The usual limitations around source accuracy, gaps, unavailable data and news events remain.
