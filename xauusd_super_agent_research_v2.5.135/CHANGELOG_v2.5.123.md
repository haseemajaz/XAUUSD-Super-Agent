# v2.5.123 — Selected-signal review navigation

- Completed the previously unfinished navigation improvement from v2.5.122.
- Added verified selected-signal summaries and “Go to selected detail” shortcuts to Research signals and Session signal history.
- Added “Continue reviewing” links from Signal detail to Research signals and Session history.
- Explicit navigation focuses a visible section heading and scrolls the correct desktop/mobile container. The original History tab action remains responsible for tab state.
- Supported direct fragment links to the otherwise hidden History panel, including opening a link in another tab.
- Added wrapping light/dark navigation cards, 44px links, visible focus and safe literal text handling.
- Selected-detail shortcuts require strict feed freshness and exact current-signal identity, checked again when activated.
- Preserved list filters, selected signal, chart timeframe, history records and research values. Background refresh and selection do not programmatically move focus or scroll.

No research, strategy, sizing, risk, dependency-requirement or execution changes. Execution remains disabled. This is a downloadable build, not an installed upgrade. Synthetic browser tests do not replace authentic broker replay or native Windows/MT5 acceptance.
