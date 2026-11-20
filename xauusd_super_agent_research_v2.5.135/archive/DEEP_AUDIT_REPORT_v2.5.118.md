# v2.5.118 — Market snapshot: clearer quote hierarchy and context

## Visual improvements
The Overview market summary now has a named Market snapshot section, an explicit Mid price · USD label, and a Since prior scan label for the existing change output. Six metrics use semantic definition-list pairs, quiet raised surfaces, consistent spacing and readable values. Bid and Ask are neutral rather than red/green direction cues. Spread is labelled in USD (the existing broker ask-minus-bid price difference, not pips or percentage). No value is recalculated or rounded differently.

The existing update string is labelled Server time; the note says it is server-local. Session signal is distinct from the browser-clock Session window countdown. The countdown's original text/emoji and calculation are unchanged; it is explicitly not feed health. The connection dot no longer pulses/glows. Existing positive/negative change retains its signed text and colors; no color-only meaning is introduced. Main price remains neutral.

At normal mobile widths metrics use two columns, at widths ≤350px they become single rows to avoid breaking long quote/session content into very narrow columns. Desktop uses a price region beside a three-column metric grid. Long values wrap without truncation. Header tool links retain their destinations and 44px targets. Server time is labelled in the existing live status region, with no new live regions or announcements introduced.

When the existing strict feed banner is not verified, the quote values and verified badge are visually and accessibly hidden and a waiting explanation appears: missing quotes are not zero prices. Existing pauseDashboard still clears original DOM values. CSS uses the existing verified state, not a new freshness rule. Recovery restores the original render strings. This requires modern CSS :has, tested in Chromium. Without the new CSS the original quote renderer and all IDs remain usable, but this new missing-data presentation and responsive styling are not guaranteed.

## Source investigation and scope
server.py computes change = cur - prev_price, publishes it with change_pct, then advances prev_price after publication; the visible Since prior scan label describes that existing baseline rather than daily performance. Published price is the tick midpoint. timestamp is datetime.now().strftime('%H:%M:%S'), with no timezone offset; therefore no UTC claim is added. The existing Session field comes from a SESSION signal name. The independent countdown is browser-clock driven. All research semantics remain as implemented.

Five existing payloads change: dashboard.html markup, build_info.py version and three version expectation tests. Four payloads added: static/market_snapshot.css, 16-method contract test, this report and changelog. Every original inline script across all four pages, all existing shared assets and runtime/research backend modules are byte-identical to v117 except build-version metadata. No JavaScript added, no new API calls, storage or intervals. Existing IDs retained uniquely. v117 baseline ZIP SHA256: b4b7b1379a6e0b016c29368ee5ed43990d259cb5c233fa1c3391c86ad0065708.

## Verification and review
Authoritative results are in delivery_gate.json and final logs: 3,868 unit methods per source/stage/exact ZIP, 196 focused browser assertions across both themes at ten widths, retained workspace/browser checks, 5,484 replay cases and launcher/cleanup matrices. Tests cover semantic labels, unchanged values, native quote precision, no overlaps/overflow, long values, hostile timestamp literal text, unavailable accessible hiding/recovery, missing CSS and no new requests or research selection changes.

Focused browser fixtures freeze Date.now and disable intervals to isolate action requests; the original countdown still runs once from Date on initialization. Retained browser tests preserve normal polling. Independent static HTML captures omit scripts/canvas and validate layout only. Actual primary browser screenshots exercise normal application renderers with synthetic mocked GET packets. No preview is real broker acceptance.

The first 320px visual draft kept two columns even with extreme values; it was rejected for excessive narrow-column wrapping. Final ≤350px layout is single-column. Rejected images remain in pre_refinement. Source and delivered ZIP screenshots, contrast measurements, individual visual review and archive/hash/reconstruction checks are recorded in evidence. The verified delivered v117 ZIP/evidence were restored after environment reset, and declared Python dependencies reinstalled; tests are newly executed.

## Limits
Downloadable tested build, NOT an installed upgrade. Execution remains disabled. Native Windows/MT5 and authentic broker validation remain OPEN. No prediction, trade approval or recommendation is added. Existing privacy is screen-only, not access control, and resets on reload.
