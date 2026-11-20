> Latest browser precision, local-server and UI revision: `BROWSER_PRECISION_AND_LOCAL_SECURITY_REPORT.md`. The remaining entries are historical.

> Latest desktop chart studio alert feed-scoping and notification changes: `TERMINAL_ALERT_INTEGRITY_REPORT.md`. Earlier entries are historical.

> Latest desktop chart drawing anchor and Objects panel changes: `TERMINAL_DRAWING_ANCHOR_INTEGRITY_REPORT.md`. Earlier entries are historical.

> Latest desktop chart replay boundary and presentation changes: `TERMINAL_REPLAY_INTEGRITY_REPORT.md`. Earlier entries are historical.

> Latest terminal candle CSV and export interface changes: `TERMINAL_CANDLE_CSV_INTEGRITY_REPORT.md`. Earlier entries are historical.

> Latest terminal chart publication synchronization and replay changes: `TERMINAL_PUBLICATION_SYNCHRONIZATION_REPORT.md`. Earlier entries are historical.

> Latest chart-studio indicator warm-up, tick-weighting and labeling: `TERMINAL_INDICATOR_INTEGRITY_REPORT.md`. Earlier entries are historical.

> Latest candle publication consistency and tick-volume disclosure: `CANDLE_PUBLICATION_INTEGRITY_REPORT.md`. Earlier entries are historical.

> Latest desktop chart scale, time-label and rendering changes: `DESKTOP_CHART_SCALE_INTEGRITY_REPORT.md`. Earlier entries are historical.

> Latest signal price integrity and chart-level changes: `SIGNAL_PRICE_INTEGRITY_REPORT.md`. Earlier entries are historical.

> Latest Opportunity export and publication changes: `OPPORTUNITY_EXPORT_INTEGRITY_REPORT.md`. Earlier entries are historical.

> Latest main dashboard Opportunity Radar changes and validation: `OVERVIEW_RADAR_INTEGRITY_REVISION_REPORT.md`. Earlier entries below are historical.

> Latest browser chart display changes and tests: `BROWSER_CHART_INTEGRITY_REVISION_REPORT.md`.

> Latest standalone Radar context display changes and tests: `RADAR_CONTEXT_REVISION_REPORT.md`.

# Current revision: desktop Radar integrity

See `RADAR_INTEGRITY_REVISION_REPORT.md` for the latest changes, tests and limitations. Sections below are records of previous revisions.

---

# Previous revision: response boundaries and timestamp presentation

See `DATA_BOUNDARIES_REVISION_REPORT.md` for the current changes, tests and remaining limits. The following sections describe earlier revisions and historical test results.

---

# Previous revision: independent refresh

See `REFRESH_REVISION_REPORT.md` for the current changes, validation, and remaining limits. The records below describe previous revisions and their historical test results.

---

# Technical review — setup confidence integrity

## Finding and changes

- Setups weight directional observations by confidence. The previous dashboard added raw `confidence` values without validation: numeric strings could concatenate instead of adding, and missing, nonnumeric, non-finite or out-of-range values could distort direction, share, grades or H1 context. A synthetic regression reproduced the issue in the incoming ZIP: a bullish setup remained visible with a null-confidence opposite-direction observation. This does not establish that an actual broker supplied bad data.
- For M1/M5/M15/H1, each directional observation in a timeframe must now have a complete finite decimal/scientific confidence value between 0 and 100 inclusive. Numbers and complete numeric strings are normalized numerically. If any directional confidence in a timeframe fails validation, that whole timeframe is withheld from Setups, including its alerts. Other valid timeframes can still appear. This deliberately avoids silently dropping a directional observation and presenting a potentially misleading share. Valid numeric inputs retain the existing directional thresholds, candidate rules, category scoring and grades; numeric-string aggregation changes because it was previously incorrect.
- H1 with invalid directional confidence or an explicit H1-bias observation with an unrecognized direction is unavailable. With the H1 conflict filter on, non-H1 setups are withheld when H1 context is unavailable; with it off, they may be shown with an H1-unavailable warning. Existing behavior is retained when H1 evidence is absent: the fallback treats it as neutral and does not block setups. This is not proof H1 is verified, and contradictory multiple explicit H1-bias observations are not independently resolved by this change.
- A color-and-text status lists affected timeframes, distinguishes partial/incomplete evaluation from a confirmed empty result, and explains the H1 filter. It clears when the feed is unavailable or data recovers. An unchanged refresh does not rewrite the live region. This validation is scoped to the Setups view; it does not independently authenticate the feed or comprehensively validate every field throughout the application. The chart, signal list, server, MT5 connectivity, execution restrictions and other scoring systems were not changed.

## Validation and limitations

- The focused Playwright suite tests valid and invalid confidence types, bounds, mixed numeric strings, unaffected timeframes, H1 filter on/off, malformed explicit H1 direction, same-count state changes, recovery, offline state, no write requests, 320–1100px layouts, light/dark contrast and unchanged-refresh announcements. Synthetic screenshots are included. It does not test every possible corrupt signal or authentic broker data.
- See the delivery message for exact-ZIP test results. Native Windows/MT5, real broker feeds, live OS notifications, long-running behavior, and trading performance have not been accepted. This is targeted review, not a full financial, accessibility or security certification. Browser-edition prices are indicative, not broker quotes. Research/shadow use only; execution remains disabled.

Earlier reports below are historical and describe their respective revisions.

---

# Technical review — setup numeric integrity and alert clarity

## Findings and changes

- Setup lead selection and confluence previously used `parseFloat`, which accepted malformed strings such as `3junk` as a valid 3:1 ratio. They now accept complete finite decimal/scientific numbers only. Invalid R:R values cannot qualify as a lead or contribute to category scoring, which may remove setups and their alerts on corrupted inputs. The 1.5 and 3 thresholds and valid numeric calculations are unchanged.
- Grade A in-app and OS alert price fields previously accepted numeric prefixes, zero and negative numbers. They now show `Not available` for incomplete, non-finite or non-positive prices; confidence and ratio are validated for display. Formatting alone does not validate market data or levels. The native OS notification uses the same sanitized fields. Synthetic malformed examples are not evidence of an actual broker problem.
- Nearby level comparison previously parsed partial values and called an absolute price difference “pips”. It now ignores invalid/non-positive levels, uses the same strict number parsing and displays a rounded USD price difference. The existing `< 8` price-unit threshold is unchanged. The first match may be the setup itself; this is disclosed. This is not a broker pip calculation, independent verification, or proof of a usable level. Invalid input can change this descriptive context, not setup grading.
- The setup timer is page-local and keyed by the event ID when available, otherwise by name/timeframe/direction. It starts when that key first passes the preceding setup conditions, and continues across hidden or unavailable periods; a new event ID gets a separate timer. The new explanation and metric label replace the misleading “time in list.” The dictionary no longer inherits JavaScript prototype properties, preventing certain malformed keys from defeating age tracking. Timers and alert dedup reset on page reload. Timers use the browser wall clock and may be affected by clock changes. The key store can grow during a long session; long-duration memory behavior was not tested.
- Grade A alerts remain at most once per name/timeframe/direction concatenated key per page load, including after feed recovery; enabling desktop notifications does not replay previously observed keys. The alert now explains this and the dismiss button stays legible on narrow screens. This revision does not guarantee notification delivery. The alerts still depend on browser/OS permission, timing and the page being open.
- Earlier AST-based unit fixtures lacked newer session/Alligator collector dependencies; another lacked account-clear and alert-hide stubs. The same five failures were reproduced in the input ZIP. The fixtures now supply isolated empty context collectors (whose behavior is covered separately), account clear and alert hide, while preserving their original assertions and adding two pause assertions. This repairs harness dependencies, not scanner production logic; the fixtures cannot certify live context collection.

## Validation and remaining limits

- See the delivery handoff for actual exact-ZIP test results. Focused synthetic checks exercise malformed and valid ratios, boundaries, prototype-like keys, alert values and proximity, light/dark layouts and responsive widths. Preview images are synthetic.
- Setup confidence aggregation and every other incoming field were not comprehensively audited; this is not a full-system security or financial certification. Real broker data, native Windows/MT5, native OS notifications, long-running reliability and trade performance were not tested. Browser-edition data is indicative, not a broker quote. Research/shadow use only; execution remains disabled.

Earlier reports below are historical and describe behavior at their respective revisions.

---

# Technical review and validation — browser provider-label integrity

## Finding and changes

- Previously the browser edition accepted and labeled spot and intraday data as XAU/USD per troy ounce without checking explicit provider identity labels. A response containing, for example, a silver symbol or a per-gram unit could pass its time and numeric checks and be shown under the wrong label. This is a defensive fix for contradictory or malformed responses, not evidence that the provider delivered a wrong live price.
- The spot endpoint's `spot_usd_oz` field remains the selected value. When the optional `xau` object is supplied, present `currency` and `unit` fields must match USD and troy_oz. For history, present `symbol`, `currency` and `unit` fields must match xau, USD and troy_oz. Explicitly null, malformed or conflicting fields fail closed. Incomplete metadata remains accepted for compatibility but is called out visibly. This is intentionally weaker than requiring all labels; it cannot establish the identity of an unlabeled series. Checks apply to provider assertions only and do not authenticate the data.
- The UI now emphasizes data-validation and unavailable-state reasons with readable warning surfaces in both themes. A selected window with no samples now says so instead of the ambiguous “Coverage unavailable.” No numerical calculation, desktop scanner, MT5 connection or execution safeguard was modified. Invalid spot hides dependent history; invalid history leaves valid spot visible but disables history, statistics, chart, table and CSV. Valid recovery restores them.
- Provider reference: https://xaus.com/api/openapi.json describes `spot_usd_oz` and intraday point prices in USD per troy ounce. The intraday response observed on 2026-11-14 included `symbol`, `currency`, and `unit`, but its status was stale, so it was not accepted as evidence of a working fresh history feed. Provider schema may change and any compatible missing-field policy cannot prove identity.

## Validation and limits

- New synthetic tests cover complete, missing, partial, mismatched, null, wrong-type, case-variant and hostile identity fields; outage, stale and recovery states; hidden exports and statistics; no mutation requests; light/dark themes; responsive widths; and text contrast. The exact extracted ZIP is tested again, alongside retained browser and desktop regressions. Previews contain synthetic prices, not live broker data.
- This is a targeted review, not a full technical, accessibility, security or financial certification. Live fresh history, real broker, native Windows/MT5, OS notification and long-running reliability acceptance were not tested. Browser data are indicative reference prices, not broker quotes. The project remains research/shadow only with execution disabled.

Earlier reports below are historical.

---

# Technical review and validation — research-signal focus recovery

## Finding and change

- The desktop dashboard already supported keyboard selection and retained focus when the same card survived a redraw. But if a live update removed the focused Research signals card, the DOM replacement left focus on the document body, disorienting keyboard and assistive-technology users.
- When the same signal remains, focus is restored to that card; when it has gone from the displayed list, focus moves to the Research signals heading. A visible, polite status explains what happened. The heading has an explicit focus outline in both themes. The notice clears when focus moves elsewhere. The change does not force scrolling; the browser may still adjust its scroll position when list content shrinks. It does not steal focus if the user already moved to another control.
- This is a presentation and focus-management change. It does not change signal eligibility, ranking, price calculations, alerts, broker integration or execution restrictions. The notice refers only to the displayed list, not an order, position, or permanent deletion.

## Validation and limitations

- The included `tests/browser_signal_focus_recovery.cjs` uses synthetic data and covers keyboard selection, same-card redraw, changed identity, removed card, empty list, unavailable feed, user-initiated focus changes, heading focus indication and responsive light/dark layouts. It checks no non-GET requests. Preview screenshots are synthetic and not broker quotes. Selected retained desktop and browser regressions are rerun on the extracted release; exact results are in the handoff.
- This is a targeted improvement, not a full software, accessibility, financial, or security certification. Screen-reader combinations, real broker feeds, Windows/MT5, OS notifications, and long-running reliability were not tested. The project remains research/shadow only with execution disabled.

Earlier reports below are historical.

---

# Technical review and validation — browser response freshness revision

## Findings and changes

- The browser edition previously checked the spot observation time and freshness state but did not check the provider's response-generation `updated_at`. An internally inconsistent response could therefore claim a recent observation while carrying an old generation time. XAUS documents `updated_at` checks for consumers behind caches (https://xaus.com/api/).
- Spot now requires a valid explicitly zoned ISO timestamp for both response generation and observation; both must be nonfuture and at most five minutes old. The observation cannot be more than one second newer than the response. Invalid calendar dates fail closed. The card displays the response-generation time separately from the observation time, in the user's browser time zone. Missing, malformed or stale spot response time hides the price and derived history.
- For history, a present `updated_at` must be a valid nonfuture timestamp no older than 15 minutes, and no retained valid sample may be over one second newer than it. A history response without `updated_at` still uses the existing latest-sample recency check and the interface states that response time was not supplied. This is deliberately weaker than verifying response generation: it cannot prove the response was recently generated. An unavailable live intraday response observed during this review omitted `updated_at` despite the broad documentation, so assuming the field always exists could unnecessarily hide the series. No live fresh history response was verified.
- Client-side expiration reevaluates both observation and available response times. The screen clarifies that spot and history refresh separately, improves explanatory text size, and replaces the false “history unavailable” note for a valid single sample with “Needs at least two samples.” The range remains the min/max of the one point and no percentage change is computed.
- This checks data consistency and timing, not data authenticity, market accuracy, price executability or provider reliability. Correct device time remains essential. If XAUS changes its schema, the browser edition can fail closed until updated. No desktop calculation, MT5 integration, trade execution, stored outcomes or safeguards were changed.

## Validation

- Synthetic browser tests cover absent, stale, invalid, future and contradictory response timestamps; missing versus invalid history metadata; single samples; expiration, offline behavior, responsive layouts, light/dark themes and no write requests. The core tests exercise ISO calendar validity, time zones, age boundaries and timestamp ordering. Screenshots use synthetic data, not live quotes.
- The extracted ZIP's specific test results are recorded in the delivery handoff. These are targeted checks, not a full-system security or financial audit. Native Windows/MT5, real broker data, fresh live history, long-running uptime and trading performance remain untested. Research/shadow only; execution remains disabled.

Earlier reports below are historical.

---

# Technical review and validation — session label/time consistency revision

## Finding and changes

- The prior dashboard checked session label and UTC timestamp separately but did not check that they agreed with the detector's fixed UTC hour ranges. A “London Open Session” label at 04:00 UTC could therefore be treated as unflagged. Two earlier synthetic browser fixtures unintentionally used that contradictory combination, so their earlier passing results did not verify label/time consistency. They have been corrected to 08:00 UTC for London; a dedicated mismatch regression now covers the defect.
- For a present separate `research_context` field, the dashboard now checks the recognized label against its nominal decision time using the current detector's fixed UTC-hour rules. A mismatch is unavailable in the session status and selected-observation checklist. With the session filter enabled it hides affected setups; with the filter explicitly disabled, setup cards can appear with an unavailable-context warning. This can change research setups and associated alerts on inconsistent snapshots. The detector, scores, execution safeguards, stored outcomes and backend were not changed.
- The browser mapping mirrors the detector and can drift if the detector changes; a new parity test compares it against the actual Python detector at every hour, each boundary and the second before each boundary for M1/M5/M15/H1. Maintainers must update both when detector hours change. This fixed-hour policy is not an independent calendar, verification of the real market session, authentication, or proof of data accuracy. It does not itself enforce a maximum decision-time age. The existing scanner separately validates nominal candle age before publication, but broker clocks and finality remain unverified. Legacy snapshots with no separate context field retain the older signal-list fallback without the new check; a present malformed or empty field does not use fallback.

## Validation

- The detector parity test checks 120 synthetic closed-candle cases from the actual Python detector and all five alternative labels per case, including boundary seconds. Focused browser checks cover label/time mismatch, status and checklist explanation, filter on/off, stale-feed recovery, GET-only requests and responsive light/dark states. Retained suites and exact-ZIP checks are recorded in the delivery handoff.
- Targeted review only: no native Windows/MT5, real broker feed, OS notifications, long-running reliability or production security acceptance was performed. Research/shadow only; execution remains disabled.

Earlier reports below are historical. The inconsistent fixture correction and new consistency gate above supersede any earlier implication that the prior label/time pairing was validated.

---

# Technical review and validation — session-context integrity revision

## Findings and changes

- The prior dashboard accepted a recognized session label from the separate `research_context` even when its direction or timestamp was invalid or its decision time lay in the future. The timestamp was optional and shown only if parsable. That could allow a setup through the enabled session filter based on malformed context.
- For a present separate context field, the classifier now requires neutral direction, a valid UTC calendar time for each candidate, a single consistent decision instant, and a finite publication scan timestamp. It rejects times more than one second beyond publication; conflicting sub-millisecond decision times also fail closed. A missing, empty, malformed, conflicting or unrecognized context remains unavailable. Field absence alone retains the historical signal-list fallback, which does not require direction or a timestamp. This legacy compatibility path is less strict and is not a guarantee of accurate context.
- Setup status distinguishes malformed direction, invalid time, conflicting times and future time, while the checklist shows the nominal candle-decision time for accepted/flagged context. These are label-based heuristics; the timestamp is not a live session clock, and the feed has not been independently authenticated. With the default filter on, rejecting corrupted context can suppress setups and associated research alerts. With the filter explicitly off, setups may still show and carry a warning.
- UTC timestamp validation now also rejects impossible calendar dates in the separate Alligator context. Detector logic, strategy scoring thresholds, broker integration, order execution restrictions and stored outcomes were not modified. Alligator matching remains a not-sleeping test, not directional alignment.

## Validation and limits

- Focused synthetic browser tests cover recognized and flagged labels, direction, malformed and future times, invalid calendar dates, conflicting timestamps (including sub-millisecond values), equivalent UTC spellings, legacy fallback, filter off/on, stale-feed recovery, no mutation requests, and responsive light/dark layouts. Selected retained regression suites and release ZIP checks are documented in the delivery handoff.
- This is a targeted review, not a complete audit or production certification. We did not test native Windows/MT5, real broker feeds, OS notifications, long-running reliability or live trading. Research/shadow only; execution remains disabled.

Earlier reports below are historical and their test counts refer to those earlier revisions. The current strict validation supersedes prior descriptions of timestamp handling.

---

# Technical review and validation — Alligator context revision

## Findings and changes

- The web scanner publishes filtered directional signals only; the original Alligator sleeping state is neutral and is omitted, while other detector observations can be excluded or truncated. The selected-observation checklist consequently could not reliably see the available detector state in the previous revision.
- The scanner separately publishes `alligator_context`, derived by running the existing Bill Williams detector on M1/M5/M15/H1 closed-candle frames. Only recognized Alligator labels, valid pattern geometry, matching type/timeframe and consistent label/direction combinations are published. The collector returns no context when no detector state is available; per-frame exceptions are logged and treated as unavailable. Data is prepared and published with the completed scanner snapshot, and live-publication masking and invalidation clear it on feed loss.
- The checklist reads the separate field, requires a recognized non-conflicting same-timeframe label, consistent direction, one valid nominal close time and no future decision time relative to scan publication. An absent field from an older server falls back to its signal list; a present empty or malformed field does not. Identical repeated entries are accepted; conflicting labels or timestamps are unavailable. These checks are display/context validation, not authentication or independent verification of broker data.
- The row now says **Alligator not sleeping**; a matching non-sleeping result does not assess agreement with the selected direction. Sleeping is not met, and missing/conflicting context is unavailable. The closed-candle decision time is nominal UTC; actual broker finality and clocks remain unverified. The original detector and its thresholds were not redesigned or independently validated.
- The context is not inserted into directional signals or the confluence engine, filters, saved setups, alerts or execution paths. Only checklist context presentation changes; signals, strategy scoring and execution safeguards were not changed. Previous session-context, confluence-overlap and stored-outcome caveats continue to apply.

## Validation

- Seven synthetic Python tests exercise the actual existing detector across sleeping, rising, falling and awakening candle series in four timeframes, invalid geometry and timestamps, separation from signal arrays, live-view masking, and a synthetic atomic publication/invalidation path. They are not live MT5 acceptance.
- The focused browser test covers light/dark, 320–1440px, selected timeframe, neutral sleeping, opposite-direction non-sleeping, duplicate/conflicting labels and times, invalid/future timestamps, missing/malformed arrays, legacy fallback, stale-feed clearing and recovery, and no mutation requests. Representative mobile and desktop screenshots were visually reviewed. Current exact-ZIP test counts are recorded in the delivery handoff.
- This is a targeted review, not a full-system audit or production security certification. Native Windows/MT5, real broker data, OS notifications and long-running reliability remain untested. Research/shadow only; execution remains disabled.

Earlier reports are historical. Their statement that the Alligator checklist only uses the published signal list is superseded by this revision for servers exposing the new field.

---

# Technical review and validation — context publication and evidence revision

## Findings and changes

- **Correction to prior revision:** The actual web scanner discards neutral `WATCH` observations before publishing `signals`. The scanner's named session observations are neutral; its context-rescoring step can also drop low-confidence labels. Therefore the preceding revision's enabled same-timeframe filter could hide real setups because its synthetic tests placed neutral context in the signal list. Those tests did not establish live end-to-end support.
- A separate `research_context` array now carries recognized neutral session labels from `detect_session_and_gold` on M1/M5/M15/H1 closed-candle frames. It is published atomically with the normal scanner snapshot, omitted on detector failure, cleared on invalidation and masked by the same freshness boundary. It does not enter `signals`, the confluence score, directional weighting, alert calculations, or the stored setup writer. The dashboard and selected-observation checklist use this field for the session classifier; an older server without the field retains legacy signal-list behavior. A present but malformed field is not used as a fallback. Missing or flagged context still fails closed when the filter is on. A recognized label may now allow previously hidden setups and associated research alerts.
- The label refers to the nominal decision time of the latest closed candle for that timeframe, displayed in UTC. It is not a current-clock session check, verified broker calendar, guarantee of candle finality, or trading approval. The timeframe’s latest candle and the source clocks must themselves be valid; real broker timing was not tested.
- The setup score counts category matches; the same signal object can satisfy more than one category. The earlier wording implying independent confirmation was incorrect. The expandable evidence view now shows the first matched observation per category, clearly flags shared representatives, and says the broad confluence session category is separate from the session filter. This presents the existing algorithm without changing scores or thresholds. Displayed representatives depend on input order; distinct representatives are not proof of statistical independence.
- Stored setup generation is separate server code, uses the full signal list and does not apply the visible Setups filters. Its category rules differ in some names, and its saved `session_name` still takes the first session-type directional signal across timeframes. Stored history is not reclassified or rewritten. A notice now flags this separation. The Alligator checklist still depends on filtered/truncated directional signals, so neutral sleeping states are normally absent; it reports unavailable, not a pass.
- Fixed the H1 conflict-filter tooltip to say off on initial load. No strategy, confidence, ranking, execution, broker, or order logic changed. Do not infer an execution or trading approval from any label.

## Validation in this revision

- Five new Python tests exercise the real session detector on 28 synthetic closed-candle timeframe/hour combinations, including low-confidence and flagged labels, and check publication separation, stale masking, malformed shape, invalid timestamps and scanner wiring. These are component and wiring tests, not a live MT5 scanner run.
- The setup evidence browser suite tests overlap, first-match order, separate/empty/malformed/wrong-timeframe/flagged context, the checklist consumer, offline masking, literal hostile text, contrast, and widths from 320 to 1440 in light/dark themes. The retained session, setup-card and research suites use synthetic data. Current exact counts are in the delivery handoff.
- Selected Python publication, UI, account and history regressions, plus the browser edition tests and exact-ZIP verification, are reported in the delivery handoff. Visual review covers representative light/dark mobile cards, overlap warnings, status timestamps and desktop views. All images use synthetic data.
- This is a targeted technical review, not a full audit or live-system certification. Native Windows/MT5, broker feeds, OS notifications, long-running reliability and production security were not tested. Research/shadow only; execution remains disabled.

Earlier reports below are historical; their counts do not describe this revision. The previous session-filter report did not account for neutral context being excluded by the real scanner; the correction above supersedes any implication that the prior revision had been proven on a real scanner.

---

# Technical review and validation — setup session filter revision

## Finding and changes

- The previous `getSessionQuality` chose the first `SESSION` record across all timeframes and returned `ok: true` when none existed. Session-type records can also contain day profiles and other context. With the default session filter enabled, a setup could therefore pass on missing, wrong-timeframe or unrelated evidence.
- The enabled desktop Setups session filter now requires one recognized, unflagged session label in the setup's own timeframe. Explicit Asian and dead-zone labels are flagged; missing, unrecognized session-like or conflicting labels are unavailable. Consistent duplicates are allowed. The checklist and filter share the same label-based classifier. Unrelated known context such as day profiles is not interpreted as a session label. Unknown formats cannot be assumed to be an actual market session. An accepted label is not independent verification of the session or a trading recommendation.
- This intentionally changes which research setups pass and therefore can change the Grade A alerts produced from them. The user can explicitly turn off the filter; surviving cards then visibly say the filter is off and label the context as flagged, unavailable or recognized. Other ranking, score thresholds, confluence logic and execution restrictions were not changed. The on/off toggle does not persist across page reloads.
- The new responsive status panel displays per-timeframe label status for timeframes with directional observations, not a count of eligible setups. It distinguishes verified-empty from unavailable feed and updates when the filter changes even if there are no signals. When a focused setup is removed by refresh or feed loss, focus returns to the setup heading if possible, using prevent-scroll; physical scroll may still change when the page becomes shorter.
- **Remaining limitation:** The separate confluence `session` category remains the old name/type heuristic on directional observations with sufficient R:R. It may count other session-type patterns and must not be confused with the newly corrected filter or independent session validation. The display describes matched categories as separate heuristics.

## Validation in this revision

- 214 synthetic setup-session browser assertions in light/dark themes and widths 320–1440px cover all supported session labels, missing, wrong-timeframe, conflicting and unrecognized labels, duplicate labels, unrelated context, filter on/off, feed loss/recovery, separate timeframes, ordering, focus recovery and text contrast. Representative status and off-card screenshots were visually inspected.
- Retained synthetic desktop checks: 133 setup-card, 115 detail, 107 selection-refresh, 81 active-observation, 91 signal-list, 162 checklist, 218 market snapshot, 214 history/feed, 84 history-filter, 182 account-currency and 214 chart-workspace assertions. Existing setup-card and checklist tests were updated for the corrected behavior. Synthetic data is not broker acceptance.
- 135 targeted Python tests, including setup-control contracts, local Flask endpoint clients and mocked GUI tests. Flask was installed separately for testing; a mocked GUI test intentionally logs `Dashboard failed: no display` and passes. The separate browser edition passed five data tests and one local launcher smoke test.
- The root and desktop SHA-256 manifests were regenerated. Final exact-ZIP tests and manifest verification are reported in the delivery handoff. Source, launchers, tests, both editions and historical docs remain in the bundle.

This is a targeted revision, not a full-system audit, security review, native Windows/Tk or MT5 test, or real-broker acceptance. Execution remains disabled; no accuracy, profitability or continuous-availability guarantee. The session classifier relies on current exact scanner labels and current verified snapshot contents, not an independent clock or broker check.

Earlier reports below are historical; their counts are not claims of new runs unless repeated above. The previous setup-filter limitation is addressed only as described in this revision; the confluence limitation remains.

---

# Technical review and validation — research checklist revision

## Findings and changes

- The old checklist marked “Alligator not sleeping” as passed whenever the selected observation name lacked the word “sleeping.” That was not evidence of any Alligator state. It now checks recognized Alligator observations in the selected timeframe of the verified current snapshot. Missing, unrecognized or conflicting candidate labels show unavailable; consistent duplicate labels are accepted. Sleeping is not met; explicitly recognized eating or awakening is matched. No Alligator calculation is performed by the checklist.
- The old session row used the first session-type observation from any timeframe and classified any name without certain keywords as acceptable. Session-type records also contain day profiles and other context. The checklist now uses recognized session labels in the selected timeframe, disregards unrelated scanner context, and makes missing, unrecognized session-like or contradictory labels unavailable. This is a display heuristic, not an independent session or broker verification. Explicit Asian and dead-zone labels are cautions; other recognized labels mean only “not flagged by this checklist.”
- Checklist status words, readable markers, clear timeframe/source labels and mobile wrapping reduce reliance on color. The 68% and 1:3 criterion labels now describe their actual comparisons instead of calling them a generic minimum or gold standard. Existing numeric thresholds are unchanged.
- **Separate unresolved limitation:** `getSessionQuality` in Setups is unchanged. It uses the first `SESSION`-type observation across timeframes, which may be other context, and returns `ok: true` for a missing session. The setup session filter can therefore allow a setup without verified session context. The Setups tab now explicitly warns about this, and its button is associated with that warning. Setup filtering, ranking and confluence calculations were not changed; the new checklist does not gate them. Treat the setup category as research only, not a safety control.

## Validation in this revision

- 162 synthetic checklist and warning browser assertions across light/dark themes and 320–1440px. They cover explicit sleeping/eating/awakening, absent and conflicting candidates, different timeframes, other scanner context, duplicate observations, feed loss/recovery, display contrast, selected-observation switching and warning accessibility. Representative mobile and desktop, available/unavailable/caution/offline states were visually reviewed.
- Retained synthetic desktop suites: 115 signal-detail, 107 selection-refresh, 81 active-observation, 91 signal-list, 133 setup-card, 218 market-snapshot, 214 history/feed, 84 history-filter and 182 account-currency assertions. Fixtures are synthetic, not live broker data.
- 117 targeted Python unit/integration tests including local Flask endpoint clients and mocked GUI tests; five separate browser-edition data tests and one launcher test. Flask was installed separately in the test environment; a mocked GUI test intentionally logs `Dashboard failed: no display` and passes. Two existing browser tests were updated to reflect the corrected checklist statuses and actual scanner session labels.
- Root and desktop SHA-256 manifests were refreshed. Final exact-ZIP checks are reported in the delivery handoff. The complete source, tests, launchers, browser edition and historical documentation remain included.

This is a targeted review, not a full-system audit or penetration test. The scanner, setup-ranking, broker integration and execution logic were not changed in this revision. Native Windows/Tk, MT5 and real-broker acceptance were not performed. No guarantee of accuracy, profitability or continuous availability. Execution remains disabled.

Earlier reports below are historical; their test counts are not claims of new runs unless repeated above.

---

# Technical review and validation — market snapshot revision

## Findings and changes

- The server supplied zero change at the first scan when no previous completed scan existed. The server now publishes `change_baseline_known` with each live cycle and clears it when live state is invalidated. Existing change calculations remain unchanged. The dashboard treats a missing/false flag or invalid change fields as unavailable, instead of presenting a fabricated zero; an actual zero is still shown. The comparison is rounded and can span gaps in completed scans.
- Malformed optional change fields could interrupt the top-bar renderer. They are now checked for finite numeric values. The snapshot takes its count from the freshness-validated publication and rejects malformed server-local clock strings. Display-only precision for midpoint and spread preserves unusually small nonzero values with scientific notation, with rounding disclosed. The unavailable comparison has a labelled warning in each theme.
- The server metadata and desktop dashboard were changed together. The independent browser edition, signal calculations, risk rules, MT5 integration and execution restrictions were not changed in this revision.

## Validation in this revision

- 117 targeted Python unit and integration tests, including new comparison metadata tests, desktop market/account/history contracts, mocked legacy GUI and real local Flask endpoint clients. Flask was installed separately for the test environment. A mocked GUI startup test intentionally logs `Dashboard failed: no display` and passes.
- 218 focused synthetic browser assertions across light/dark themes and nine widths (320–1440px), covering first scan, malformed/missing values, genuine zero, numerical extremes, verified count, timestamps, feed loss and recovery, and warning contrast. Representative available, unavailable and offline views were visually reviewed.
- Retained desktop synthetic suites: 182 account-currency, 214 history/feed, 84 history-filter and 214 chart-workspace assertions. Browser edition: five calculation/validation tests and one local launcher test. These checks do not validate broker data.
- Both included SHA-256 manifests were regenerated. Exact-release-ZIP tests and manifest verification are listed after extraction in the delivery handoff; the test scripts are included for rerunning.

This is a targeted revision, not a full-system audit or penetration test. Native Windows/Tk, MT5 and real broker acceptance were not performed. Account and quote freshness checks are not proof of broker correctness. No profitability or continuous-availability guarantee is made. Execution remains disabled.

Earlier reports below are historical; prior test counts are not claims of new runs unless listed above.

---

# Technical review and validation — legacy account and freshness revision

## Findings and changes

- `gui_dashboard.py` and `dashboard.py` previously prefixed account amounts with dollar signs regardless of broker currency. Both now use a shared presentation-only formatter that preserves a validated supplied currency label, discloses missing currency and withholds amounts when required values are invalid. It makes no conversion. Formatting can round values; unusually small or large values use scientific notation. Long server labels are truncated and control characters replaced for safe display. The console explicitly identifies its data as a caller-supplied snapshot and does not verify account freshness.
- The Tk dashboard retained a prior account when a later update omitted account data, and a stale tick could leave old quote/account values visible. A new observation replaces the prior account; missing or stale ticks suppress the quote, account and current signal display, with recovery on a fresh update. The fake fixed +0.00% change placeholder now says change is unavailable. This is presentation gating using the existing tick freshness check, not proof of account correctness or independent broker freshness.
- Tk account text now uses a two-line layout and a calculated 8.46:1 text/background contrast for the selected colors. Native Tk rendering was not available in this test environment and was not visually validated. The main web dashboard now presents missing currency with an additional text-labelled warning treatment in both themes.

## Validation in this revision

- 17 new Python tests cover the formatter, actual console render, malformed fields, hostile metadata, stale/absent/future tick handling, account replacement, expiry and recovery. Tk tests use mocked widgets.
- 11 existing mocked GUI integration/startup tests and 43 existing desktop account/history/feed contract tests.
- 182 synthetic main-dashboard account browser assertions, 214 retained history/feed assertions and 84 retained history-filter assertions; five browser-edition calculation tests and one launcher smoke test.
- Main-dashboard account warning, normal, offline and privacy states were reviewed in light and dark themes, with warning views at 390px and 1440px. The included SHA-256 manifests were refreshed.
- No research-engine, risk-rule, MT5-feed or execution changes. Full desktop regression, real Windows/Tk, MT5, broker acceptance and security penetration tests were not performed. Execution remains disabled; no profitability or availability guarantee is made.

Earlier reports below are historical. Any previously noted legacy currency limitation is addressed only within the scope described above.

---

# Technical review and validation — account currency revision

## Finding and change

The MT5 feed supplies an account currency, but the main web dashboard previously prefixed account balance, equity, P&L and free margin with `$` regardless of that currency. This can misrepresent non-USD accounts. The main dashboard now displays the supplied, conservatively validated broker currency as text, or explicitly labels the currency unavailable. It does not convert amounts. Values are formatted with up to eight fractional digits or, for extreme magnitudes, scientific notation; displayed values may be rounded. Negative zero is not shown as a loss. All four account amounts are withheld if any required value is invalid. On feed loss the displayed amounts and currency are cleared. The on-screen privacy toggle remains a presentation-only mask.

**Known remaining limitation:** The older console dashboard (`dashboard.py`) and Tk GUI (`gui_dashboard.py`) still use `$` for account amounts regardless of currency. This revision did not correct or test those interfaces. Use the broker terminal to verify account currency and values.

## Validation for this revision

- 160 synthetic browser assertions cover multiple currencies, unusual or missing currency labels, malformed data, finite negative/zero and extreme values, feed loss and recovery, privacy, contrast and layouts from 320–1440 px in light and dark themes.
- 214 retained history/feed and 84 history-filter synthetic browser assertions; 43 existing account/history/feed unit/contract tests.
- Five browser-edition data tests and one local-launcher smoke test. Browser edition code is unchanged in this revision.
- Representative account-panel screenshots were inspected in both themes, including currency-unavailable, offline and privacy-masked states.
- Research engine, MT5 feed, execution logic and other desktop views were not changed. This is not a full-system, security, broker or native Windows/MT5 acceptance test. No profitability or availability guarantee is made.

The following records describe earlier revisions, not new tests or current unqualified claims.

---

# Technical review and validation — desktop history revision

## Current revision

This complete bundle retains the separate browser edition and the v2.5.135 desktop research engine. It updates the desktop history presentation, not the signal calculations, MT5 integration, broker interaction or execution restrictions. The desktop version identifier intentionally remains v2.5.135.

Investigation found that history is a bounded page-session subset: scan cycles can select a top observation, and the retained list deduplicates by name and timeframe. It should not be interpreted as a complete history of all signals or trades. The revised interface explains this and adds local search and direction filters, filtered and full counts, a clear action and a distinct no-matches state. Filtering does not change retained history, selected observations or other filters. Existing freshness checks continue to gate detail actions. If the optional filter script cannot load, its controls are hidden.

## Current validation

- 31 existing desktop session-history and feed unit/contract tests.
- 84 focused synthetic desktop filter browser assertions cover combined filters, counts, focus, no-match states, hostile text, changes while filtering, feed loss/recovery, optional-script failure, themes and widths from 320 to 1440 pixels.
- 214 retained desktop history/feed synthetic browser assertions.
- Reviewed representative desktop history screenshots in both themes. Testing uses mocked data; it is not a broker or MT5 acceptance test.
- Complete bundle and desktop SHA-256 manifests were refreshed. The existing browser edition code and research engine are not modified by this revision.

No full desktop regression suite, native Windows/MT5 installation, real broker acceptance, security penetration test, continuous-operation guarantee or profitability validation was performed for this revision. The execution restriction was not changed. No credentials or runtime data were intentionally added.

## Previous browser-edition review (historical)



- The previous chart offered only a fixed window and its table contained only 10 values. The selected window now drives the chart, all-sample table, CSV, observed range, first-to-last change and 20-sample mean. The mean is deliberately withheld when 20 recent contiguous samples are not available.
- The chart uses actual timestamp positions and breaks across gaps over ten minutes; isolated single observations remain visible. Coverage reports observed span, invalid rows and large gaps without claiming complete coverage.
- The original browser code could accept a quote up to a minute in the future and had no upper response-size or numerical sanity guard. Future timestamps are now rejected; oversized series and conflicting duplicate timestamps fail closed, invalid rows are excluded, and prices below one US cent or above USD 1 billion per ounce are rejected so tiny malformed values cannot display as $0.00.
- Offline events cancel in-flight work and clear quotes immediately. Request generation guards prevent a late response from restoring data after an offline event. Expiry is reevaluated periodically and before refresh when the page becomes visible. CSV download is disabled when data is unavailable.
- Current/error states, compact window controls, mobile chart layout, keyboard-focusable sample table and expanded/collapsed indicator were improved in light and dark themes. A local-only launcher avoids requiring the user to manually pick a port or publish the site.

## Validation performed

- Five Node calculation/validation tests cover valid/future/stale inputs, malformed values, duplicate collisions, data gaps, selection and calculations.
- 108 synthetic browser assertions at 390px and 1280px, in light and dark themes, cover selection, download, table, conflicts, rate limiting, stale and offline recovery.
- 26 additional synthetic browser assertions at 320px and 768px cover gapped series, one sample, bad rows, offline/in-flight races, and expiry after returning to the tab.
- At that time, 13 existing v2.5.135 desktop history/feed contract tests ran; the desktop code had not been changed in that earlier revision.
- Browser screenshots were inspected, including selected, expanded and unavailable states. The local-only launcher passed one HTTP smoke test. XAUS spot and intraday endpoints both returned HTTP 200 in one browser test of the source build; future availability is not guaranteed. Synthetic checks do not demonstrate live broker behavior.

No Windows/MT5 native acceptance, real-broker replay, profitability proof, penetration test or full-system certification was performed. There is no guarantee the external data provider remains available. The included execution restriction is unchanged.
