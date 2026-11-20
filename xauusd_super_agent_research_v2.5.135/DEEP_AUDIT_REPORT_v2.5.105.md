# v2.5.105 — discoverable timeframe navigation

## Outcome
The horizontally scrollable timeframe row now has explicit previous/next controls only when it overflows. All eight original timeframe buttons remain; native swipe/scroll and native selection still work. Selected timeframes are revealed after selection, active-chart changes and viewport resizing. Scrolling itself does not change timeframe or research state. Unchanged sync updates do not pull a manually scrolled row back to the active selection.

Keyboard ArrowLeft/ArrowRight and Home/End move focus within timeframes; Enter/Space retain native activation. Navigation stops at endpoints, uses disabled edge controls, does not add a separate row, and respects reduced-motion needs by using instant horizontal-only scrolling. No vertical page jumps are requested. New controls have accessible names, controls relationships and 44px targets. Clear drawings also receives an explicit accessible name; its action is unchanged.

## Visual design and tradeoffs
At 320px the verified baseline had a 288px timeframe viewport for 398px of content, leaving W1 entirely offscreen without explicit navigation affordance. New arrows make available overflow clear. They occupy horizontal room, so fewer timeframe buttons are visible at once; partially visible unselected buttons remain within the intentional horizontal viewport. No horizontal page overflow. At widths where all timeframes fit, redundant arrows are hidden. 4px internal padding protects focus outlines; this increases the timeframe row height by 4px compared with v104. No extra row or smaller touch targets were introduced. The drawing-tool strip remains horizontally scrollable and is outside this scoped navigation change.

Both themes, widths320/390/650/768/1100/1440 and single/four-chart layouts are covered by synthetic browser checks. Four enabled/disabled navigation glyph contrast pairs exceed4.5:1. A clipped endpoint focus outline was found during visual review and fixed before source freeze. This is not full accessibility, assistive-technology, native-device or cross-browser certification. See companion visual_review.md, repro_before, features105_source/fresh and independent capture_html preview. Static preview freezes the strip's horizontal offset, reflected controls and native canvas images without running application code.

## Verification and provenance
Built from the verified v2.5.104 delivery ZIP. Baseline:3606 unit tests. Source, stage and exact extracted ZIP acceptance:3626 tests each, including20 new presentation regressions. Retained scenarios:6337=5484 replay/matrix+728 launcher+125 cleanup. Exact ZIP browser:268 new assertions+2100 retained workspace/feature assertions+30 Overview+28 helper assertions. These are per-suite assertions/scenarios, not distinct real-world trading workflows. delivery_gate.json and logs are authoritative.

Initial baseline run failed because this sandbox was missing the already-declared Flask dependencies (3415 tests discovered;1 failure,8 errors). Restored declared Flask/flask-cors packages and reran the untouched baseline successfully. The failed run is retained as environment evidence, not an acceptance result. No requirements edits, test skips or weakened retained expectations. Initial candidate acceptance also caught a new external-script reference violating the existing loading contract. Integrated navigation into the existing shared presentation script and preserved that assertion; all acceptance is rerun from the corrected source. The v104 browser harness uses its original saved header geometry in retained104_before, separate from the new v105 clipping reproduction.

Release:581 payload hashes plus one manifest,582 ZIP entries. CRC/membership, post-test payload equality and portable exact reconstruction required. Companion evidence has its own manifest; SHA256SUMS covers all delivery files.

## Scope and safety
Original terminal inline runtime is byte-identical to v104. Changes are timeframe navigation wrapper/buttons, the clear-drawings accessible name, a presentation-only addition to the existing shared UI script and scoped CSS, plus version/tests/docs. No strategy, risk logic, formulas, chart drawing geometry, backend/API, MT5 data ownership, replay/alert behavior, persistence, dependency requirement or execution change. Navigation does not write research state or storage and makes no network requests. The existing shared script prefix is byte-identical; the appended handler waits for DOMContentLoaded and exits on pages without the timeframe rail. If the navigation enhancement is unavailable, arrows stay hidden and native horizontal scrolling/selection remain available.

All captures use synthetic fixtures, not broker data. No installed system was modified. Order execution remains disabled. Native Windows/MT5 and authentic broker acceptance remain OPEN.

## Handoff
Back up runtime state, stop the old process, verify checksums, extract fresh, and complete native shadow-mode acceptance before use. Do not overwrite live state or treat mocked MT5 LIVE labels as authentic connectivity.
