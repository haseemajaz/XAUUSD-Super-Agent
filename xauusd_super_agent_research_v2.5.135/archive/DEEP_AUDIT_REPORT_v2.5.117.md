# v2.5.117 — Readable signal categories and corrected counter bindings

## Improvements
The Overview's 16-category horizontal strip becomes a native Signal categories disclosure, closed initially to keep the chart compact. Enter/Space or pointer expands a wrapping grid with readable full labels. All categories are reachable without sideways scrolling. Grid rows stretch consistently and long values wrap. Open state survives normal feed refreshes; reload starts closed. No new JavaScript or persistence is introduced.

The summary total and category counts are shown only when the existing feed banner reports verified. Unavailable/stale feed instead shows Unavailable and explains that missing counts are not a confirmed zero. A verified zero snapshot still displays Total: 0 and zero counts. Counts cover the full verified signal snapshot, not chart/list filters, and are not probabilities or trade approvals. CSS reads only the existing verified-feed presentation; its strict freshness logic and existing stale-feed interval are unchanged. The new presentation requires modern CSS :has support, tested in Chromium; native Windows acceptance remains open.

## Reproduced bug and correction
The original renderer rPC writes p-ind, p-vol and p-sess, but the old HTML used p-in, p-vo and p-se. A 16-signal synthetic fixture reproduced all three old counters stuck at zero. The HTML IDs now match the existing renderer. No counting algorithm changed. Fixtures verify each of 16 categories equals one, including Indicators, Volume and Session. Existing renderer precedence is preserved: a named EMA Trend Pullback is counted in that strategy bucket before generic INDICATOR. These are snapshot classifications, not new detections or approvals.

## Scope
Five existing payloads change: dashboard.html, build_info.py and three version expectation tests. Four are added: signal_categories.css, a 16-method unit module, this report and changelog. Every original inline script across all four pages remains byte-identical. Existing shared assets and research/runtime backend modules remain byte-identical to v116 except build-version metadata. v116 ZIP SHA256: 050e15fd783a869048070fcfd918ff309e2eb6cf93dd3c76faebb932096fb5d7.

The total and the other 13 counter IDs are retained. Three incorrect IDs are deliberately replaced. Native disclosure does not change filters, selected setup, chart timeframe or quality settings. Missing new CSS retains native disclosure and corrected count bindings, although the legacy horizontal layout and original missing-data presentation return. No API calls, new intervals, formulas, execution permissions or storage.

## Verification
Final authoritative results are in delivery_gate.json and evidence logs: 3,852 unit methods per source/stage/exact ZIP (16 new), dedicated browser tests in both themes at nine widths, retained chart/strategy/list and earlier workspace checks, replay and launcher/cleanup matrices. Tests cover all 16 mappings, refresh/recovery, full-snapshot scope independent of list filters, long counts, native keyboard, unavailable versus verified zero, accessible hiding and missing CSS. Focused browser time is frozen and intervals disabled to isolate action requests; retained tests preserve normal polling.

Initial visual review found inherited important padding and centered alignment causing uneven category rows. It was rejected and corrected with scoped overrides; the draft remains in pre_refinement. The verified delivered v116 ZIP and portable evidence were restored after the ephemeral environment reset; declared dependencies were reinstalled. Final logs are from the restored baseline and new build, not prior-release results.

## Limits
Synthetic UI only; not broker data or trading recommendations. Tested downloadable build, NOT an installed upgrade. Execution remains disabled. Native Windows/MT5 and authentic broker acceptance remain OPEN. Existing screen privacy is not access control and resets on reload.
