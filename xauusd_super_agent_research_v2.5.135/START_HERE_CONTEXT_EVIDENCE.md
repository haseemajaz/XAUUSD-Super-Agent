> **Current revision:** See `START_HERE_ALLIGATOR_CONTEXT.md` for the later Alligator context correction.

# Start here — context and evidence revision

This is the full desktop source application, based on v2.5.135, plus the earlier dashboard and session-filter revisions. Follow `START_HERE_v2.5.135.md` for setup and use the project-root `START_HERE.md` to choose the separate browser edition. Extract into a fresh folder after backing up your data; do not overwrite a running installation. Python, dependencies, Windows and MT5 require separate setup.

## Important correction from the preceding revision

The live scanner did not publish the neutral session observations used by the preceding Setups session filter. With that default filter on, real setups could therefore stay hidden despite available session context. This revision derives separate neutral labels directly from the same closed-candle session detector for M1, M5, M15 and H1, and publishes them with the completed, freshness-checked scanner snapshot. They do not become directional signals, enter confluence scoring, or get saved as setups. If context cannot be produced, the enabled filter still fails closed.

The displayed UTC decision time is the nominal close time of the last candle in that timeframe, not necessarily the current market clock or proof that a session is active. Broker timing, clock alignment and feed quality require independent validation. Scanner errors, missing or conflicting context and feed loss can still hide setups. Compared with the preceding release, more setups and associated Grade A research alerts may now appear when a recognized, non-flagged label is available. Filter-off behavior remains explicit and marked; no order execution is enabled.

## Understand the category count

Open **Research context** on a setup card to see the first matching observation for each category. One observation can match multiple categories; the score is not a count of independent confirmations. Name/type rules are heuristic. The confluence session category is a separate broad rule, not the Setups session filter. Category scores, ranking and their thresholds have not been redesigned.

Stored research outcomes are produced separately from the visible Setups list: its active filters do not control what the server saves, and server category rules differ in several names. Stored `session_name` uses the first session-type signal, not this new same-timeframe context, and is not verified session attribution. Old records are not rewritten. Treat results as research rather than broker fills or trading advice.

The Alligator checklist still only sees observations in the published directional signal list. In particular, neutral sleeping states may be absent, and available states can be filtered out or truncated; unavailable is not a pass. See the root `AUDIT_AND_VALIDATION.md` for exact tests and limitations.

Execution remains disabled. No live broker, native Windows/MT5, OS notifications, performance or production security acceptance was performed in this revision.
