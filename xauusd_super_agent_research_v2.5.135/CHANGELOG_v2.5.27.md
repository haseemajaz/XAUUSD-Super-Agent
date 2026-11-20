# v2.5.27 — Unified live-view and terminal safety

## Corrected
- /api/state and terminal snapshots could return old quote/signal values as connected when
  scanner polling was recent but the actual broker observation was stale.
- Charts/opportunities and derived APIs lacked the dedicated packet endpoints' freshness policy.
- System health could overlook broker quote age; unavailable client displays could retain an
  old price, selected setup, chart or healthy operations badge.
- Separate quote/chart publication phases could expose new bars alongside the prior quote.
- Chart adapters rounded away broker precision and chart responses hard-coded XAUUSD.
- Terminal price alerts could fire from disconnected/stale cached quotes and during replay.
- Persisted/outage cross baselines, duplicate observations and out-of-order asynchronous polls
  or timeframe responses could misrepresent current alert/chart context.
- Time labels appended Z to already aware timestamps, making the parsed date invalid.
- Disconnect failure reporting could reference an undefined traceback on a previously clean run.

## Maintenance safeguards
- Shared fail-closed live_publication view: age, scope, finite quote geometry and payload shapes.
- Coordinated quote/chart lock order, precommit preparation and freshness recheck after lock waits.
- Explicit ready/stale/publication metadata, resolved symbols and source-precision chart values.
- Sanitized unavailable API views and immediate shutdown view/publication gating.
- Bundled local browser helper, five-second poll timeouts, freshness watchdogs and display cleanup.
- Current-publication setup selection only; stale selections/history cannot become live instructions.
- Fresh distinct observation alerts, reset cross baselines and replay alert pause.
- Request generation guards, explicit chart errors and correct aware timestamp display.
- Internal AI cache omitted from normal /api/state responses; scoped AI export remains supported.

## Validation / compatibility
784 source tests passed, including 33 new regressions and real Flask 3.1.3 route responses.
122 Python files and 2 standalone + 5 inline JavaScript bundles passed syntax checks.
Web DB schema remains 4; paper ledger/tracker remain 3. No history reset or schema migration.
Install the complete package (including static/live_safety.js) and hard-refresh the browser.
No trading strategies, expanded timeframe coverage or automatic execution added. Intended
Windows/MT5 shadow, real-browser rendering/notifications, clock and scale testing remain open.
