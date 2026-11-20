# Grouped indicator library and visible mobile navigation — v2.5.101

## Outcome
A focused visual/interaction presentation refinement on verified v2.5.100. The indicator dialog now separates Price overlays and Lower study into semantic fieldsets, presents explanatory cards with native checkboxes and On/Off text, and shows a compact selection summary. Its header and Done action stay outside the internally scrolling body. On narrow screens, all four workspace navigation links are visible in a wrapping equal-width grid instead of requiring horizontal discovery.

No installed system was modified. Trading strategy, risk, indicator calculations, API/MT5 ownership, chart rendering/geometry, replay core, alert triggering and dependencies remain unchanged. Execution remains disabled. Browser fixtures and captures are synthetic.

## Reproduced issues and changes
1. At 320px in the baseline, Radar lab extended to x=377px inside the horizontally scrolling workspace link strip. This is discoverability loss, not page-wide overflow. The shared mobile navigation now uses four equal columns and wrapped text, preserving 44px minimum targets, all link destinations, current-page semantics, appearance selector and research-only messaging. At 390px the existing compact-header regression remains satisfied. This applies to Overview, Chart studio, Radar lab and Analytics; their content layouts are otherwise unchanged.
2. Baseline indicator selection was a flat nine-row checkbox list with small kind badges. Grouping now puts the multiple-overlay rule and the exclusive-lower-study rule beside their respective controls. Descriptions explain indicator names, not trading recommendations or data readiness. On/Off means selected in the UI, not that sufficient history or verified feed data is available.
3. The summary names the selected lower study and number of overlays. It updates from the existing normalized selection whenever the existing list renderer runs; no new persistence or indicator formula is introduced. Clearing the selected lower study still hides the lower panel. Selecting another still replaces it. Native checkbox semantics and Space/Tab focus retention remain intact.
4. Dialog chrome is fixed within an 88dvh-capped flex layout: header, locally calculated-data scope, selection summary and Done action stay visible while cards scroll. Desktop cards use two columns; mobile cards one. Longer mobile scrolling is an intentional trade-off for explanations and readable targets. The scope copy explicitly says settings apply to every chart, not just the active one. The sidebar indicator rows retain their original markup and behaviour.

## Verification
- Baseline release SHA-256: 18431f95c6cd739ac68ca448f6d66265942e33775b08c667e9a2871c0644b381. CRC and 569 baseline payload hashes verified.
- Untouched baseline: 3,538 unit tests. Source, clean stage and exact-ZIP extraction: 3,554 each, including 16 new helper/markup/style regressions.
- 6,337 retained synthetic scenarios unchanged: 5,484 replay/matrix, 728 launcher and 125 cleanup.
- Exact extraction: 538 new synthetic browser assertions; 1,034 retained workspace/feature assertions, plus 30 Overview and 28 helper assertions. Navigation tested on all four routes at 320/360/390/650/768/1440px in both themes. Dialog tested at 320/390/768/1440px × 568/1000px heights in both themes, including internal scrolling, header/Done visibility, grouping, selection sync, exclusive lower studies, keyboard focus retention, focus trap, Escape/Done and launch-button focus restoration. Counts describe assertions/scenarios, not statistical acceptance.
- Syntax/static assets, production allowlist, archive membership/CRC, 572 payload hashes, post-test source/stage/extraction equality and portable exact patch reconstruction checked. Raw final logs and delivery_gate.json are authoritative.
- Scope comparison verifies the terminal script is byte-identical except added presentation metadata/helpers and the list renderer's modal-output/summary assignment. All selection, persistence, formulas, chart methods, polling, offline handling, replay, alerts, keyboard handling and open/close functions remain unchanged. Production edits are limited to build identity, terminal dialog presentation and shared CSS.
- Sequential visual observations and required helper render are recorded in visual_review.md. Static mobile preview reflects live control values and native-resolution chart canvas images.

## Environment and limits
The restored sandbox lacked Flask again. Initial baseline import errors are retained as development history; declared Flask/flask-cors dependencies were installed locally and baseline rerun successfully. No requirements edits, skipped assertions or weakened original tests. Version-literal tests only track the new build identity; 16 new tests exercise the real presentation helpers.

This is not a full redesign, a new indicator search/editor, synchronized replay, authentic broker aggregation validation, all-browser/device certification or manual assistive-technology acceptance. The dialog's settings apply immediately as before; Done closes it rather than committing a draft. Selection summary is descriptive, not a data-availability badge. Mobile navigation uses short wrapped labels, which may increase its row height at narrow widths. Existing long multi-chart pages remain. Native Windows/MT5 and authentic broker acceptance remain OPEN. No profitability or automatic execution claims.

## Safe handoff
Release: xauusd_super_agent_research_v2.5.101.zip, 572 payloads plus manifest. Companion evidence contains baseline/final captures, raw checks, scope comparisons and exact portable source patch. SHA256SUMS_v2.5.101.txt covers release, evidence and report.

Back up runtime state, stop the old process, verify checksums and extract to a fresh directory. Do not overwrite a running installation or copy synthetic fixtures into runtime state. Complete native shadow-mode validation before relying on the installed UI.
