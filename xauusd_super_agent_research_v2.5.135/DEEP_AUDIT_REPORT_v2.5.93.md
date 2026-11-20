# Deep audit and interface release — v2.5.93

## Outcome and scope

A UI-focused maintenance release of the verified v2.5.92 baseline. Chart Studio, Radar Lab and the standalone Analytics screen received the main visual work. Overview gained the same navigation and appearance selector. This is a downloadable build; no installed trading system was modified.

This is not an error-free certification, proof of profitability, or live-trading approval. All screenshots and browser fixtures are explicitly synthetic. A missing MT5 publication is still unavailable: no prices or candles are invented to make a blank chart look active.

## Verified baseline

- Input ZIP SHA-256: `94e7c970fe2e6ab997021c257b115964d974eceac6ff7ef0309049d6cdeb64b9`.
- Archive CRC and all 543 baseline payload hashes verified.
- Unchanged baseline: 3,377 unit tests passed locally before comparison.

## Reproduced defects and corrections

### Radar publication status and stale displays

Before: five HTTP-503 JSON responses could still produce an Updated stamp and green live dot. A failed refresh did not clear prior rankings and context. Independent endpoint requests were combined without checking scanner-cycle identity.

After: all five responses must be successful, ready, fresh and from the same publication ID, account identity, symbol and scan count. Mixed cycles, failures and expired publications clear the view and its KPIs. Requests are single-flight, bounded to six seconds and aborted on exit. A one-second publication watchdog clears expired displays. Invalid or unavailable data is not treated as an empty verified market. A valid zero RSI/percentile is retained rather than replaced with 50.

### Studio typing, preferences and chart transitions

Before: typing r15 in an alert field enabled replay and changed the timeframe; storage denial threw an uncaught error during save. Saved settings accepted invalid shapes and values. Timeframe labels could change while the old chart remained visible pending a request.

After: chart keyboard shortcuts ignore editable fields. Preferences validate layout/timeframes/studies/drawing shapes/alert types before restoring; saved crossing baselines are cleared. Browser storage failures do not break the session and receive a visible notice. Chart requests have cancellation, a six-second timeout and sequence guards. Timeframe changes clear the previous series immediately; invalid native-number candle geometry is refused. Replaced chart observers/requests are disposed. Snapshot polling is single-flight. Invalid/empty active charts also clear their sidebar indicators. Unavailable snapshots clear every chart legend/OHLC label, cancel in-flight chart requests and reset the publication cache so recovery within the same scanner cycle reloads the charts. Empty charts cannot create invalid drawing coordinates. Radar text embedded in Studio is escaped. Indicator dialogs have an accessible name, focus entry, Tab containment, Escape close and focus return. Automatic notification permission prompting was removed; in-app alerts remain available, and already granted browser notifications are unchanged.

### Standalone Analytics

Before: mobile document width was 620px at a 390px viewport; missing Chart.js stopped the page with Chart is not defined. Failed result/confluence fetches could leave old figures visible. No-results copy incorrectly described a live run and a 60–90-second completion time.

After: a viewport declaration, responsive grids and locally scrollable tables prevent whole-page overflow. Failed result refreshes hide the old report and destroy all four charts; failed live-context requests clear old grades. Requests are bounded and single-flight. A missing chart renderer leaves validated text/tables available with an explicit notice. Missing simulations and regime context receive explicit empty/hidden states. The copy describes saved legacy results and the separate offline report accurately. Live-run controls remain disabled.

## Visual and usability improvements

- Shared Overview / Chart Studio / Analytics / Radar Lab navigation.
- System, Light and Dark appearance choices, safely persisted when browser storage permits.
- Neutral surfaces, consistent borders and semantic colors rather than neon gradients.
- Larger labels, axis text and 44px button/select/input targets; visible keyboard focus and reduced-motion support.
- Desktop Studio gives the price chart the primary column; mobile multi-chart layouts stack full-height charts rather than squeezing four charts into one small area.
- Mobile panels stay in document flow instead of obscuring the chart. Unavailable-feed messages explain the state without implying a successful connection.
- Radar has balanced context panels, direction/timeframe/grade filters, visible candidate counts and a Reset filters action.
- Analytics has a Refresh saved results action. Wide result tables scroll inside their own labelled region.
- Visual inspection corrected cross-page CSS collisions, a squeezed multi-chart layout and light-theme contrast before packaging.

## Validation

- Source, clean-stage and fresh extraction of the exact final ZIP each pass **3,398 tests** (21 new workspace regressions).
- **5,484** retained replay/matrix outcomes remain equal to the verified baseline, plus **728** retained launcher faults and **125** retained cleanup faults: **6,337 retained cases** in total.
- **80** new browser assertions across Light/Dark Studio, Radar and Analytics; **30** retained Overview browser checks; **28** retained dashboard helper boundary checks.
- Browser checks cover desktop 1440px/mobile 390px, populated and unavailable views, four-chart mobile layout, alert editing, denied storage, malformed candles, dialog focus/close, filter/reset, failed requests, missing chart renderer, publication expiry and mixed-cycle refusal. They exercise extracted application files with mocked local API responses, not live broker data.
- Local Python/JavaScript syntax and referenced assets checked. Exact payload membership, ZIP CRC and per-payload SHA-256 verified before/after tests.
- A content patch and independent reconstruction procedure reproduce the release payload bytes from the verified baseline. Evidence contains raw logs, fixtures, before/after reproduction and screenshots.

The final evidence gate JSON records actual counts, payload membership and ZIP hash. Gate execution must succeed before this report is distributed as a completed release.

## Intentionally unchanged

No strategy thresholds, risk limits, execution permissions, dependency requirements, MT5 ownership code, statistical algorithms or server/API contracts were changed. Build identity and narrowly updated test harnesses accompany the interface edits. A pre-existing closed-bar test fixture could cross a real minute boundary after the scanner captured its clock; its synthetic candles now include a one-minute closure guard, with a deterministic rollover regression. No production clock or candle-readiness rule was relaxed. Historical evidence is not rewritten and runtime data is not migrated.

## Remaining acceptance gates and limitations

1. Native Windows/MT5 shadow acceptance remains OPEN. This Linux environment cannot validate the user's installed MT5 terminal, broker symbol mapping, Windows locks, display scaling, notification integration or device/browser combinations.
2. Authentic broker-data replay remains OPEN. Synthetic browser/replay tests do not establish real-world performance, order-fill behavior, liquidity or costs.
3. Real unavailable publications must be diagnosed in the running scanner/MT5 environment; styling is not a repair for missing broker data. Confirm terminal connection, scanner completion and chart endpoint readiness in shadow mode.
4. Browser checks are bounded: Chromium at selected widths/themes, not a universal accessibility certification or exhaustive browser/device audit. Small-screen toolbars and wide data tables intentionally scroll within their own regions.
5. Mixed-cycle Radar requests are refused, not automatically merged. On rapidly changing cycles it may wait for a later coherent refresh; no backend atomic aggregate endpoint was added.
6. Browser preferences are convenience-only and local to a browser profile. Denied storage makes them session-only; corrupt entries are filtered, not written back as repaired evidence.
7. Only one lower study is drawn at a time by the existing Studio renderer (first enabled in its established order). This release does not change that calculation/display contract or introduce new trading studies.
8. Saved legacy results and offline research reports remain separate formats; no automatic importer or live backtest execution was enabled.
9. Orphan files after denied deletion, platform-specific filesystem failures and other residual limits documented in earlier audit reports remain relevant.

## Safe installation and acceptance

Back up runtime state/database/logs/configuration. Stop the old process cleanly. Verify the companion ZIP checksum and extract into a fresh directory, not over a running installation. Follow the existing installation requirements and retain execution-disabled research/shadow mode. Confirm appearance, navigation, alert editing, chart switching, unavailable-feed handling and coherent Radar publications using the intended Windows browser/MT5 environment. Do not start automated trading on the strength of this release or its test counts.
