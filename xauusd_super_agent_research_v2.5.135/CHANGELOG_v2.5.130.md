# v2.5.130 — selection wayfinding and refresh

- Active observations show a labelled selected state and a selection summary. The explicit Go to selected detail shortcut moves keyboard focus to Signal detail when requested, with no automatic scrolling on selection or refresh. It is hidden when no current verified selection is available.
- A matching selected observation is refreshed from the current verified snapshot when direction, confidence, R:R, notes or context change. The research checklist also reflects changes in current session context. Clicking a stale card/history payload resolves to the current matching observation, not old presentation values.
- If identity changes or disappears, the old selection is cleared. The full-context disclosure remains open when the same selected observation is refreshed; changing identity closes it.
- Focus is retained where possible when Active cards are refreshed; selected feedback uses text as well as color.
- Research formulas, risk rules and order-execution restrictions were not intentionally changed. Backend modules are unchanged except the build version; version-dependent tests and presentation contracts were updated.

Tests use synthetic data. Native Windows/MT5, live-broker and desktop notification/audio acceptance remain open. See HELPING_DOCS/VALIDATION_v2.5.130.
