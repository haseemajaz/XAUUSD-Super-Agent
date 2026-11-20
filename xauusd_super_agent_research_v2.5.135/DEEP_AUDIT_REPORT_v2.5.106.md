# v2.5.106 — mobile drawing-tool palette

## Investigated issue and implemented improvement
At 390px the previous drawing strip had 492px of content in a 389px viewport. Undo ended at x424 and Clear at x476: both were offscreen. Symbol-only controls also required prior knowledge or hover tooltips.

On screens up to 650px, Drawing tools now opens a labelled two-column palette. All seven drawing tools and both original cleanup actions are reachable without horizontal scrolling. Measure spans a row; Undo last and Clear all are grouped below it. Selection has a visible accent and the collapsed entry mirrors the selected tool. Show/Hide text avoids relying on a font-specific disclosure glyph. A vector Undo icon avoids the same glyph issue. Expanded controls have at least 48px height; the entry has at least 44px.

Desktop retains the 60px icon rail, original control order and all native handlers. The mobile palette starts collapsed and does not persist a new setting. Its expanded state survives viewport changes during the current page session. When shared presentation JS is unavailable the original controls remain exposed, with mobile labels rather than an inert disclosure.

Arrow keys, Home and End move focus without activating tools; vertical movement follows the rendered rows. Enter/Space retain native button activation. Escape inside an expanded mobile palette closes it and returns focus to its entry without cancelling the selected tool. Escape elsewhere retains the original application behavior. Resize focus recovery handles the browser dropping focus to the document when a rail or entry becomes hidden. Existing Clear confirmation remains unchanged.

## Verification
Verified input: v2.5.105 ZIP SHA256 68bd77c628afd223c5f4a43c3f65579827350a95d15789f8f4124e7b800c48e9, CRC and all 581 payload hashes. Initial baseline test attempt found missing declared Flask dependencies (3435 discovered tests; 1 failure, 8 errors). Restored Flask/flask-cors in this sandbox only, without changing requirements. Untouched baseline then passed 3626 tests.

Acceptance requires the final source and exact extracted release ZIP to pass 3644 unit tests (18 new presentation contracts); 200 new synthetic browser assertions in both themes, 320/390/650/651/768/1100/1440px widths, fallback, replay, focus view, offline state, keyboard, selection, original Undo/Clear, confirmation and resize behavior. Retained workspace/browser, replay, launcher and cleanup evidence is listed in delivery_gate.json with exact executed counts. Counts are suite assertions/scenarios, not distinct real-world trading workflows.

Visual review found and corrected an unsupported disclosure glyph, duplicate Undo wording, and a resize-focus failure. Final mobile/desktop, expanded/collapsed and offline screenshots were inspected individually; an independent capture_html static preview was also inspected. New text uses existing light/dark semantic tokens. Expanded palettes intentionally move the chart down until closed. At 320px longer labels wrap instead of truncating. This is Chromium/Linux/synthetic verification, not full accessibility, cross-browser, real-device or native platform certification.

## Scope and safety
The complete terminal inline runtime is byte-identical to v2.5.105. Existing shared JS and CSS are unchanged prefixes with isolated appended presentation enhancements. No backend/API, strategy, indicators, risk, chart calculations, drawing geometry, replay mechanics, alert triggering, runtime-state persistence, dependency requirements, broker ownership or execution changes. Only the terminal drawing-tool markup, appended presentation JS/CSS, build version, version assertions and new presentation tests/docs differ. No installed system was modified. Execution remains disabled.

Native Windows/MT5 and authentic broker acceptance remain OPEN. Preview data and apparent LIVE labels are synthetic fixtures, not evidence of a connected account.

## Installation handoff
Back up runtime state, stop the previous process, verify the delivered checksums, and extract into a fresh directory. Do not overwrite live state. Complete native shadow-mode acceptance before operational use. This package was prepared and tested in the sandbox; it was not installed into your running system.
