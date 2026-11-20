# v2.5.107 — clearer Overview research-panel navigation

## Observed and fixed
Reviewed Overview, Radar lab and Analytics captures before choosing this pass. The Overview research tabs had 329px of content in a 286px tablist at a 320px viewport; History ended beyond the viewport. Labels and badge counts wrapped awkwardly. Existing generic keyboard support provided Enter/Space but did not provide a tablist relationship or roving arrow navigation.

All five research tabs now use labelled native buttons in a two-row grid for narrow panels. Larger full-width panels use one row. Radar, Setups, Backtest, Active and History retain their original order, counts, contents and actions. Plain labels replace decorative emoji/uppercase. Selected state uses text, a border, tint and inset underline rather than color alone. Minimum target height is 48px. Counts wrap instead of truncating when unusually long. The compact grid adds about 41px relative to the measured original narrow tab row; wide layouts avoid a second row.

Native tab/panel relationships, selected state, a single tab stop and hidden inactive panels are synchronized by the existing presentation switcher. Left/Right wrap through tabs; Home/End select the endpoints. Navigation automatically activates the focused tab. Tab enters the active panel. Enter/Space retain native button activation exactly once. Modified shortcuts are left alone. The existing generic helper no longer applies button-style aria-pressed to these tabs. No other generic keyboard behavior is removed. If the new arrow-key asset is unavailable, native button selection and selection semantics still work.

The visual review also found a misleading Backtest empty state saying Run Backtest and requiring MT5 connectivity, although the visible control only refreshes saved research outcomes. Empty/error/refresh labels now describe saved results accurately. Error text is escaped before insertion so server messages are displayed literally. Long messages can wrap. No live run was enabled, and no backend data-loading behavior was changed.

## Verification and limits
Input: verified v2.5.106 ZIP SHA256 3baee8fe875423ad85ae201ef5a34ae0b8d0ea265550dd9b5b3422f28d6eab09, CRC and 584 payload hashes. Untouched baseline: 3644 unit tests passed. New acceptance: 3669 unit tests, including 25 new presentation/keyboard contracts, and 290 new synthetic browser assertions. Source, stage and exact extracted-ZIP results plus retained suite counts are recorded in delivery_gate.json in the companion evidence.

Both themes; widths320/390/599/600/760/761/1100/1250/1251/1440; all five panels; focus and keyboard activation; original setup input retention; programmatic switching; offline/recovery; unusually long badge values; error escaping; and missing new asset were exercised. Each representative source screenshot was inspected individually, with an independent capture_html static render. Sampled text/meaningful border contrast checks are in contrast_checks.json. This is Chromium/Linux/synthetic evidence, not full WCAG, assistive-technology, cross-browser or real-device certification. Assertion/scenario counts are not unique trading workflows.

## Scope
Changes are confined to Overview tab/empty-state markup, the switchTab presentation function, saved-results display strings and message escaping, one presentation helper selector, appended Overview CSS, one small page-specific keyboard script, build identity, tests and documentation. Exact scope checks verify that all other inline script bytes remain unchanged after normalizing only those explicit presentation edits; the helper's chart calculations are byte-identical. Shared workspace JS/CSS, terminal including its v106 drawing palette, Radar/Analytics pages, backend/API, strategy/risk, formulas, chart geometry, alert behavior, runtime ownership, persistence, dependencies and execution are unchanged.

No installed system was modified. Execution remains disabled. Native Windows/MT5 and authentic broker acceptance remain OPEN. All screenshot values, HEALTHY and LIVE labels are synthetic fixtures, not proof of broker connectivity or expected performance.

## Handoff
Back up runtime state, stop the previous process, verify checksums and extract fresh. Do not overwrite live state. Complete native shadow-mode acceptance before operational use. The updated ZIP is prepared and tested in the sandbox, not installed in the running system.
