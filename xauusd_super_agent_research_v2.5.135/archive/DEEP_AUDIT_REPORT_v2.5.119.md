# v2.5.119 — Readable signal details and complete research context

## Visual fixes and feature
The Overview's selected signal gains a named Signal detail region, readable neutral signal title, compact direction/category badges, semantic level definitions and quiet price cards. Entry, stop and target explicitly use USD. Risk / reward retains its original 1:x representation. Stop loss / Take profit labels no longer hard-code down/up arrows, which were misleading for a sell scenario with stop above entry and target below it. Existing level strings and research selection stay unchanged.

Confidence score keeps its original percentage string but explicitly states it is not a calibrated win probability. A neutral blue visual bar avoids treating a heuristic score as trade approval. Entry/risk-reward/timeframe and title are neutral; stop/target risk colors retain explicit text labels. The card states research scenario only, not an order or trade approval; execution disabled.

New native Full research context disclosure displays the entire existing selected signal context string safely as text. The old renderer still writes only its 160-character excerpt; it is preserved but hidden once the helper initializes, avoiding duplicate content. The new disclosure makes no request and does not change any signal. It starts closed on a different selection and preserves its open state through ordinary refreshes with the same selected object. No-context selections hide the disclosure. Invalid/unavailable selection clears the added context and closes the disclosure.

Verified-empty and unavailable states are distinct. Empty says no research signal selected and explains a verified cycle may contain none. Unavailable says details are hidden until verified and missing data is not a no-signal result. In both states the level/score body is hidden from visual and accessible presentation; existing original clear/pause handlers still clear their values.

## Display-only implementation
A new page-local helper reads existing G.state/G.sel using the existing strict XauLiveSafety.isFresh function, updates added DOM nodes and observes card mutations/feed-banner state. It does NOT assign research state, replace original callbacks, add API requests, intervals, timers, storage or calculations. Safe textContent handles the full context, including hostile-looking text. A guarded class toggle avoids observer feedback loops. Long level strings (>18 displayed characters) switch the level grid into single-column display; at ≤350px the grid is also single-column. Full values wrap rather than truncate. Original numeric formatting is preserved, not recalculated for precision.

If the helper is missing, the original renderer still updates all IDs and its context excerpt remains visible. If new CSS is missing, helper hidden states and native disclosure remain functional but the refined styling is absent. Added helper fails closed for detail availability if the original freshness API is absent. Modern supported Chromium tested; native Windows acceptance remains open.

Five existing payloads change: dashboard.html markup, build_info.py and three version expectation tests. Five added: signal_detail.css/js, an 18-method unit module, this report and changelog. All original inline scripts across four pages, all existing shared assets, backend and research/runtime modules remain byte-identical to v118 except build-version metadata. Baseline v118 ZIP SHA256: acf8ce3a9d4b7808de5a1b1300da50ad9304e00b4fa33950ef4da49975f4b024.

## Verification
Final authoritative logs/gate cover 3,886 unit methods per source/stage/exact ZIP, 182 new browser assertions in both themes at ten widths, all prior workspace checks, 5,484 replay cases, launcher and cleanup matrices. Focused cases verify original displayed values against baseline, buy/sell/neutral selections, misleading arrow removal, score caveat, complete context tail beyond 160 characters, native Enter/Space/focus, unchanged selected object/API counts, open-state refresh, different-selection reset, empty/unavailable/recovery, safe hostile text, long-value layout and missing-helper fallback.

Focused harness uses a fixed Date/Date.now and disables intervals only to isolate display actions; retained browser tests preserve normal polling. Primary screenshots use the original application with synthetic mocked GET responses. Independent static HTML captures omit scripts/canvas and validate layout only. Individual visual review, contrast measurements, source/exact screenshot comparison, manifests/CRC/hashes and portable reconstruction are included. No screenshot proves real broker acceptance.

The verified delivered v118 app/evidence were restored after environment reset; declared Python dependencies reinstalled. An initial acceptance run was stopped (root and descendants) after visual review requested more spacing above expanded context. The rejected capture/interrupted log are retained; the final build was repackaged and all acceptance gates rerun without payload changes. No installed runtime modified.

## Limits
Synthetic preview, not broker data or a trading recommendation. Downloadable tested build, not installed. Execution remains disabled. Authentic broker and native Windows/MT5 validation remain OPEN. Existing screen privacy is not access control and resets on reload.
