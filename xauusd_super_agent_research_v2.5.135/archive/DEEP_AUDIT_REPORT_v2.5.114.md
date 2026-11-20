# v2.5.114 — Research signals: visible context and clear recovery

## Improvements
The Overview signal list now has a named section, a visible matching-count/timeframe/strategy summary, and a Clear list filters action. The five timeframe controls are native buttons with existing pressed-state synchronization. Keyboard activation and visible focus are retained; clearing returns focus to All. The selected strategy is readable near the list even if its original horizontal strategy rail is offscreen. That rail itself is not redesigned.

Three empty states now differ: filters hiding existing signals; a verified snapshot with no signals; and unavailable or stale verified data. Only filtered-empty offers filter recovery. The existing 30-card limit is explicitly disclosed when the original matching total exceeds rendered cards. These are presentation changes, not new scanner decisions.

## Behavior and safety
Clear invokes the original timeframe and strategy callbacks. Chart timeframe, selected signal, quality filters, raw signals, original deduplication/order/counting/card rendering and 30-card cap are unchanged. No new API calls, polling, storage, formulas or execution permissions. Summary text is inserted as literal text, never interpreted HTML. A missing helper leaves the original filtering operable and hides unusable recovery controls. A missing new stylesheet still leaves recovery operable.

Existing inline scripts in all four pages remain byte-identical to v113. Existing shared assets and research/runtime backend modules are byte-identical, excluding build-version metadata. Five existing payloads change: dashboard markup, build_info.py and three version expectation tests. Five payloads are added: signal_list.css/js, one test module, this report and changelog. Baseline v113 ZIP SHA256: 2f9dcb2c3641bd8f44f145e5f81c6b760df6c1a9a85f4e4df91eac65087c9018.

## Verification
The delivery gate and evidence contain final authoritative results: 3,804 unit methods per source/stage/exact-ZIP copy (16 new); dedicated browser coverage of both themes, eight responsive widths, keyboard input, context, recovery, three empty states, deduplication, cap, literal-text safety and missing assets. Retained workspace checks, replay matrices and launcher/cleanup comparisons are rerun. Individual screenshot inspection and independent bundled-helper captures supplement structural assertions. The focused interaction harness freezes time and disables interval polling to isolate action-generated requests; retained harnesses preserve normal polling behavior.

Initial browser runs exposed test-only focus-modality and mutated-locator mistakes. Their failed logs are preserved and are not counted as passing acceptance. Final logs supersede them.

## Limits
All examples are synthetic UI fixtures, not broker data or trading recommendations. This is a tested downloadable build, not an installed upgrade. Execution remains disabled. Native Windows/MT5 and authentic broker acceptance remain OPEN; LIVE/HEALTHY preview labels are not such evidence. Existing account masking remains screen-only, leaves values in the DOM and resets on reload.
