# v2.5.121 — Research signal cards: labelled levels and visible selection

## Investigation
The latest signal list still displays shorthand E/SL/TP and an unqualified percentage, with no visible selected-card state. The existing shared dashboard_view.js enhancer already provides role=button, tabindex=0 and Enter/Space activation on clickable cards; keyboard activation was not broken. This pass improves presentation and selection feedback rather than claiming a new keyboard implementation.

## Changes
The existing list cards retain their original renderer and clickS callback. A page-local helper appends a semantic definition list labelled Entry · USD, Stop loss · USD, Take profit · USD and Risk / reward. It copies the original rendered strings without reformatting or recalculating prices, preserves original toFixed rounding, and hides shorthand only on successfully enhanced cards. Level values are neutral; stop/target meaning is in text, not color alone. Large value strings use full-width rows. The original raw .sc2 remains available for fallback.

The percentage now says Score, and a list-level note explains that scores are research confidence, not win probabilities. Full titles wrap on their own row; badges and timeframe stay readable. The selected signal has a blue boundary, aria-pressed and “Selected · Details shown above”; other cards say View signal details. Comparison uses the original rendered name, direction and timeframe, matching the existing dedup identity. Star prefix is removed only for original strategy cards. Original shared keyboard behavior remains authoritative; no new click/key handlers are installed. Selection feedback follows original detail DOM updates and rerenders.

## Scope
New signal_cards.css/js, a contract-test module, this report and changelog. Five existing files changed: dashboard.html includes/help markup, build_info.py version and three version expectation tests. Every original inline page script, existing shared asset and runtime research/backend module (except build metadata) remains byte-identical to v120. Original filtering/dedup/30-card cap, price strings, score thresholds, selection freshness and callbacks are unchanged. Helper uses DOM MutationObservers, safe textContent and original selected-state reads. It adds no API requests, timers, storage or research-state assignments. If helper is absent, original shorthand, cards and callbacks remain usable; new formatting/pressed feedback is absent. CSS absence affects presentation, not callbacks.

## Validation and evidence
Authoritative final counts and results are in delivery_gate.json and evidence logs. Unit tests run on source, staged payloads and exact delivered ZIP. Focused browser checks cover both themes, ten widths, semantic labels, exact original buy/sell price strings, once-only Enter/Space, selection sync, chart/filter/quality state preservation, GET-only requests, raw dedup/cap, filtered/verified-zero/unavailable/recovery, large values, literal hostile names and helper fallback. Retained prior browser, replay and launcher/cleanup suites are also run. Prior retained107 disconnected-fixture stabilization is retained: mock API remains offline for the offline assertion, then restores fresh data. Original assertions and normal polling remain enabled.

Focused tests fix Date/Date.now and disable intervals to isolate requests; retained tests preserve ordinary polling. Independent static HTML captures omit scripts/canvas and validate layout only. All primary images are visually reviewed individually and compared source versus exact ZIP. Scoped contrast, archive CRC, payload hashes and clean reconstruction are verified. No installed runtime modified.

## Limits
Synthetic previews, not broker data or trading recommendations. Downloadable build only, NOT installed. Execution disabled. Authentic broker and native Windows/MT5 acceptance remain OPEN. No broad legacy accessibility certification claimed.
