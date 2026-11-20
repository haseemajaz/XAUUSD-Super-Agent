# v2.5.115 — Discoverable strategy filters

## Improvements
The Overview strategy rail now has a named section, a visible 11-filter hint and native previous/next buttons. The scroll track is enabled rather than explicitly hidden; actual track rendering can depend on browser/OS scrollbar settings. Arrows appear only when the rail overflows. At its ends, aria-disabled announces the boundary; controls remain keyboard-focusable and their handlers do nothing when unavailable. Scrolling does not select a strategy.

Focused and programmatically selected strategy buttons are revealed by scrolling only the rail, not the document. Existing Clear list filters brings All Signals back into view. Original labels, all 11 callbacks, signal filtering, ordering, counts and timeframe/quality/chart settings are retained. Native Enter/Space and existing pressed-state synchronization remain. No new animation or motion dependency.

## Scope and fallback
All existing inline scripts across four pages remain byte-identical. Existing shared assets and research/runtime backend modules remain byte-identical to v114, excluding build-version metadata. Five existing payloads change: dashboard.html, build_info.py and three version expectation tests. Five are added: strategy_filters.css/js, a 16-method test module, report and changelog. Baseline v114 ZIP SHA256: fe7395828cf589fd1a5a556540cf0cceed79104c200eab9a2a2501391286ec10.

No network, storage, interval polling, filtering or execution operations are added. Missing helper hides inert arrows while original filtering and horizontal scrolling remain. Missing stylesheet still permits native scrolling/callbacks. ResizeObserver handles overflow changes, with a tested window resize fallback. Hints use textContent, not HTML insertion.

## Verification and rebuild provenance
Final authoritative results are recorded in delivery_gate.json and evidence logs: 3,820 unit methods per source/stage/exact delivered ZIP, including 16 new methods; dedicated browser tests across both themes and nine widths; retained signal-list/earlier workspace tests; replay and launcher/cleanup comparisons. The focused interaction harness freezes time and disables intervals only to isolate action requests; retained harnesses preserve normal polling. Containment, 44px controls, selection/focus reveal, boundary no-op, no new API requests and missing assets are covered. Native screenshots are individually inspected and supplemented by independent bundled-helper captures.

Before the environment reset, browser development exposed an aria-disabled click test mistake (corrected to keyboard activation), a pointer-versus-keyboard focus assertion (corrected to actual keyboard input), and an eight-pixel All Signals offset (fixed by explicitly returning the first filter to the rail start). That workspace was lost before packaging. The verified delivered v114 ZIP and its portable evidence were restored, the source/test changes rebuilt, declared dependencies reinstalled and all final acceptance rerun. Pre-reset results are not substituted for final evidence; pre-reset temporary failure logs are unavailable. The attached final logs come from the rebuilt source and exact ZIP.

## Operational limits
Synthetic UI examples only; not broker data, trading recommendations or evidence of an authentic connection. This is a tested downloadable build, NOT an installed upgrade. Execution remains disabled. Native Windows/MT5 and authentic broker acceptance remain OPEN. Account privacy remains screen-only masking and resets on reload.
