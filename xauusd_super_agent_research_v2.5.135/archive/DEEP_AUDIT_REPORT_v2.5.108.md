# v2.5.108 — readable Analytics strategy results

## Observed and fixed
The verified v107 Analytics table had 680px of content inside 254px at a 320px viewport and 324px at 390px. Only Strategy/Trades (320px) or Strategy/Trades/Win Rate (390px) were initially visible. Total R, Avg R/trade and Observed R required horizontal scrolling without a local instruction.

This pass adds a page-local Table / Cards view selector for Historical Strategy Breakdown. New visits at <=650px start with Cards; larger widths start with Table. An explicit choice survives resize, data refresh, empty results and recovery within the page visit. It is not persisted across reloads. Native buttons have 44px targets, pressed states, visible focus and labelled relationships. The status announces strategy count and chosen view only when they change.

Cards use semantic article/headings and definition lists. Each shows the strategy name, Trades, Win Rate, Total R, Avg R/trade and Observed R. The table's Win Bar duplicates the textual Win Rate and is not separately repeated. Cards copy exact already-rendered strings and inline numeric colors from the existing table; they do not parse, round, recompute, sort, filter or change result values. Positive/negative/flat observed labels remain explicit. Long names wrap; unusually long values receive full-width fields on narrow cards. Desktop Cards use two columns.

The original seven-column table remains available, with column header scopes, a named keyboard-focusable scroll region and a visible horizontal-scroll instruction. The new table minimum width is 800px so column labels have more room. If the new presentation script cannot load, the original table remains visible and unusable view controls stay hidden. Empty cards mirror the original No strategy data message. Untrusted names are inserted with textContent, never HTML.

## Verification
Input v107 ZIP SHA256: 987a7c838075405d5af2d96ca44e4d8bbbb0c9fd354275548ce5e328a4bbed00. Its CRC and all 588 payload hashes passed. Untouched baseline: 3669 unit tests passed. v108 adds 24 unit contracts (3693 total) and 206 synthetic browser assertions. Source/stage/exact extracted-ZIP acceptance and retained regression counts are recorded in the companion evidence delivery_gate.json.

Both themes; widths320/390/650/651/768/900/1100/1440; fresh desktop/mobile defaults; explicit view choice; all formatted source values; positive/negative/zero/precision cases; no network requests on view changes; unchanged summary/chart datasets and table; Enter/Space and native focus; resize/refresh retention; literal long source names; empty/unavailable/recovery; missing new script; and disabled live run were exercised. Representative rendered images are visually reviewed, including re-render after a narrow-number wrapping refinement. An independent capture_html static render and sampled contrast checks accompany the evidence. This is Chromium/Linux/synthetic evidence, not full WCAG, assistive-technology, cross-browser or real-device certification.

## Scope and limits
All existing Analytics inline scripts are byte-identical. The table renderer, charts, summary calculations, load/refresh logic, endpoints and execution controls are unchanged. Scope checks verify all shared workspace assets, Overview including v107 tabs, Chart studio including v106 drawing palette, Radar lab, backend/API, strategy/risk, persistence, dependencies and runtime ownership are byte-identical. Existing account/readiness designs and unrelated screens were not redesigned in this pass.

No installed system was modified. Execution remains disabled. Windows/MT5 and authentic broker acceptance remain OPEN. Screenshot values and LIVE/HEALTHY labels are synthetic fixtures, not proof of connectivity or expected performance. Assertion/scenario counts are not unique real-world workflows.

## Handoff
Back up runtime state, stop the previous process, verify checksums and extract into a fresh directory. Do not overwrite live state. Complete native shadow-mode acceptance before operational use. This ZIP is prepared and tested in the sandbox, not installed in the running system.
