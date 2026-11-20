# Changelog — v2.5.52

Maintenance-only coherent snapshots and precise stored UTC timing.

- Portfolio validation, exposure, weekly P&L, loss streak and session counts now derive from one materialized SQLite trade SELECT. Separate queries can no longer mix a validated old state with later writer updates.
- Paper summary obtains trade status/outcomes and candle/logic counts in one SQLite statement. A left-join anchor preserves counts for an empty trade ledger.
- Loss-streak sorting uses exact UTC datetimes with microsecond resolution, then descending trade ID for genuine ties. Closures within the same second no longer use ID as a false chronological ordering.
- UTC weekly/session cohorts and cooldown use the parsed timestamps from the same snapshot rather than independent second-truncated SQL queries.
- Shared stored-time parsing checks the original fractional precision before datetime parsing can truncate it. Legacy paper/risk opening and closure strings still explicitly interpret naive timestamps as UTC; strict identity parsing still requires awareness.
- Unsupported submicrosecond paper opening evidence blocks normal close/monitor paths and becomes confirmed checker ERROR evidence rather than a falsely profitable close. Risk rejects unsupported opening/closure precision.
- OPEN rows with final P&L or a closure timestamp now block as contradictory lifecycle evidence. Invalid snapshots return null financial metrics and zero temporal diagnostic counters rather than apparently authoritative partial-prefix counts.
- Reader paths do not begin, commit or roll back caller transactions. They work inside the existing owned admission transaction without nesting. No new persistent read-transaction lifecycle was introduced.
- Added 34 regressions including deterministic second-connection WAL commits after first-read materialization, exact chronology, empty/cross-table summary, transaction ownership, precision and lifecycle contradictions.

Schemas unchanged: web/paper/tracker 4/3/3; OHLC manifest 1. No strategy, risk threshold, dependency or order-execution addition. Existing finite arithmetic, censored-profit handling, final-admission rechecks and uncertain-transaction quarantine remain.

Compatibility: unsupported timestamp precision and contradictory OPEN lifecycle fields now block rather than silently truncating or accepting them. Legacy UTC interpretation is explicit; it is not a timezone guess. Parsed ISO timestamp forms supported by the shared parser no longer require a separate SQLite datetime parse. No historical fields are repaired or rewritten. A reader result is a coherent point-in-time view, not a reservation or latest-state guarantee after return; final admission still requires the writer-transaction recheck. Preserve coordinated runtime data and stop all launchers before upgrading. Native Windows/Tk/MT5, sustained contention/large-history behavior, forced-kill/WAL restore and broker demo-shadow testing remain gates.
