# v2.5.104 — visual presentation and candle-data readability

## Outcome
Optional Cards view for the latest ten closed candles, with full source timestamps, newest-first order, all five native-precision OHLCV fields, and an explicit empty state. Table remains the default and retains its original rows and horizontal scrolling. View selection is transient and survives ordinary rerendering, active-chart changes, replay and recovery, but is not persisted across reloads.

Mobile instrument header now pairs the instrument with Panels, and broker quote with feed status. At 320, 390 and 650px, the normal header is 27px shorter in both themes; labels and 44px touch targets are retained. Longer replay/offline labels may intentionally increase height. Desktop header is unchanged.

## Design review
Both themes and 320/390/768/1440px, single/four-chart layouts were checked with synthetic fixtures. Cards have semantic headings and definition lists, visible selected controls, 14px source values and wrapping for unusually long content. An initial two-column design split typical prices across lines in the narrow desktop panel; revised label/value rows resolved this without rounding or truncation. Full timestamps remain source strings, not converted local times. Ten cards deliberately produce a longer page on mobile. Table is still available for compact comparison; CSV exports remain unchanged.

Eight sampled new-text contrast pairs pass 4.5:1. Keyboard focus stays on the view control during rerenders; unchanged status text is not rewritten. This is not full accessibility, assistive-technology, browser or device certification. See visual_review.md, header_comparison.json, new_text_contrast.json and synthetic screenshots in companion evidence.

## Provenance and acceptance
Built from verified v2.5.102, not the unavailable v2.5.103 candidate. The earlier candidate files were not retained, so Cards was rebuilt and all results obtained anew; version 103 is intentionally skipped.

Verified baseline: 3578 unit tests. Release acceptance requires source, staged and exact extracted ZIP: 3606 tests each (28 new presentation tests); 6337 retained scenarios = 5484 replay/matrix + 728 launcher + 125 cleanup. Exact ZIP browser: 320 new assertions + 1780 retained workspace/feature assertions + 30 Overview + 28 helper assertions. Counts refer to their respective suites, not distinct real-world workflows. delivery_gate.json and execution logs in companion evidence are authoritative. Declared Flask dependencies were restored before baseline testing; no dependency-file edits, test skips or weakened prior assertions.

Release: 578 payload hashes plus one manifest (579 ZIP entries), CRC, exact file membership, post-test equality and portable source-patch reconstruction. SHA256SUMS lists delivery hashes. Companion evidence has its own full manifest.

## Scope and safety
Only candle-data view markup/rendering and scoped presentation CSS change, plus version/tests/docs. Existing table rows, chart geometry, formulas, strategy/risk logic, backend/API, MT5 data ownership, replay mechanics, alert triggering, persistence, dependency requirements and execution controls are unchanged. Header markup/actions are unchanged. ui_scope_checks.json records the pre-polish runtime comparison; final diff and inventories cover the final CSS polish as well.

All previews are synthetic, not broker data. No installed system was modified. Order execution remains disabled. Native Windows/MT5 acceptance and authentic broker acceptance remain OPEN; local mocked Chromium and Linux testing do not establish those outcomes.

## Safe handoff
Back up runtime state, stop the old process, verify checksums, extract into a fresh directory, and complete native shadow-mode acceptance before use. Do not overwrite live state or interpret ACTIVE alerts or MT5 LIVE labels in synthetic captures as notification delivery or authentic broker connectivity.
