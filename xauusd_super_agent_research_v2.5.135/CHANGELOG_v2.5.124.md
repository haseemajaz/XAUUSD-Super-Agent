# v2.5.124 — Overview Radar clarity and filter recovery

- Redesigned the Overview Opportunity Radar header with a clear heading, labelled full-width filters, explicit Selected / Select feedback and consistent light/dark styling.
- Added a displayed-versus-snapshot count and a Clear Radar filter action that uses the existing All filter without changing chart/list filters or research data.
- Distinguished filter-empty, verified-empty and unavailable data instead of reusing “No nearby qualified scenario” for all three.
- Clarified that Triggered and Release candidate are research classifications, not trade approval; scores are not win probabilities.
- Explained that CSV export covers the full current snapshot, not the display filter.
- Disabled the CSV link while the feed is unverified, rechecked freshness on activation and restored the original endpoint on recovery. The server remains authoritative.

Original Radar predicates, card rendering, calculations, research values, risk rules, dependencies and execution restrictions are unchanged. No new requests, timers or storage writes. Synthetic UI validation only; nothing installed. Authentic broker and native Windows/MT5 acceptance remain open.
