# v2.5.125 — Radar card visual audit

## Delivered changes
The Overview Opportunity Radar cards now separate entry zone, trigger, invalidation, target, risk/reward, ATR distance and estimated candle range. Titles and status/ranking are easier to scan. Eight dense context chips become labelled fields in a native expandable research-context section. Decision trace text is larger and clearer in both themes.

The new helper copies already-rendered strings. It does not parse/recompute numeric prices, scores, ratios or research outputs. Unit suffixes and fixed context prefixes move into explicit labels. Target/risk-reward splitting has a preserve-original fallback. Untrusted text is assigned with textContent; the raw scenario identity is HTML-escaped by the existing renderer.

## State and accessibility
Expansion is page-local and limited to unique nonempty current scenario IDs. Filtering away a scenario, losing verified freshness, replacing its identity or reloading resets remembered expansion. Duplicate IDs never share saved expansion. Keyboard Enter/Space uses the native details/summary control. Focus is restored only to a replaced, previously focused disclosure, when no other control owns focus; pointer navigation and window blur clear that request.

All new text is at least 14px; the summary is at least 44px high. Mobile cards have no horizontal overflow at the tested widths. Research score remains a ranking, not a calibrated win probability or permission to trade.

## Verification scope
- Source and final complete-ZIP acceptance each run the full 3,995-test unit suite and 164 focused browser assertions. Final post-seal results are recorded separately in the delivery gate; embedded audit files are necessarily pre-delivery evidence.
- Focused browser fixtures cover both themes and widths 320, 350, 390, 480, 650, 760, 761, 1100, 1101 and 1440; native keyboard operation, state retention/reset, focus, duplicate IDs, unavailable feed, long values, literal malicious text, helper failure, unchanged research/UI state and action request counts.
- Retained compatibility: 31 existing browser suites, expected 5,628 assertions. Actual results/logs are authoritative. No historical v104 before-header comparison is claimed because its original fixture is missing.
- Frozen research replay matrices: 5,484 cases, plus 728 launcher and 125 cleanup cases. Historical timed-artifact comparison has 180 Python provenance-only differences (3.13.14 versus 3.13.15); the same-runtime v124 baseline must match the new build exactly.
- Primary mobile/desktop cards and adversarial text captures are individually reviewed. Desktop Overview intentionally retains its existing independently scrolling side panel and sticky tabs. The desktop-card capture records a scrolled segment, not a whole-card mockup; additional desktop-top captures show the actual viewport. The main preview uses complete mobile cards.
- Source versus extracted complete-ZIP captures and every shipped file hash are checked after tests. Archive membership and CRC are checked. Test-generated runtime logs/caches are excluded from the release.

## Change inventory
Existing files: dashboard.html, build_info.py, README.md, and three version-expectation tests. Added: static/radar_cards.css, static/radar_cards.js, tests/test_v25125_radar_cards.py (20 contracts), START_HERE_v2.5.125.md, CHANGELOG_v2.5.125.md, and this report. The one inline renderer change is the escaped data-radar-id attribute; inline JavaScript otherwise matches v124. Backend research modules and calculations are unchanged.

## Complete package and installation
The COMPLETE ZIP contains the complete source app, previous assets/docs, launchers, requirements/config examples, tests, current guide, preview, validation summary and pre-delivery audit evidence under HELPING_DOCS. A complete-package SHA256 manifest covers all shipped files except itself. It is not a standalone compiled Windows installer; Python/dependency setup and a separately installed MT5 terminal are still required. Start with START_HERE_v2.5.125.md. Extract to a fresh folder; do not overlay a running installation or copy an older virtual environment.

Nothing was installed or deployed on the user's computer. All UI fixtures are synthetic, not live broker data. Execution remains disabled. Authentic broker replay and native Windows/MT5 shadow acceptance remain open. Offline tests do not establish trading performance, profitability, error-free operation or live safety.
