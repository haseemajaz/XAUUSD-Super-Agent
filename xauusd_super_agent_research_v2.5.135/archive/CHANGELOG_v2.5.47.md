# Changelog — v2.5.47

Maintenance-only atomic paper-check/milestone persistence.

- Monitoring quote update, merged MFE/MAE, trade-check row, quote watermark and newly eligible +1R/+2R advisory milestones now commit in one owned SQLite transaction.
- Failure/interrupt during either milestone insert rolls back the entire observation; the same quote can be replayed after successful rollback without the earlier watermark blocking recovery.
- Milestone eligibility uses the merged persisted peak inside the writer reservation, not a potentially stale open-trade snapshot.
- New immutable PaperCheck acknowledgement reports whether an observation was accepted and which milestones were newly committed. No acknowledgement escapes a commit failure.
- Legacy update_check retains its boolean API and does not implicitly create milestones. Public add_event_once remains an owned transaction; its shared insert helper never creates nested commits.
- Existing peaks must be native finite nonnegative SQLite numbers. Negative/nonfinite/text corruption is refused rather than silently repaired or propagated. Legacy NULL-as-zero compatibility remains.
- Added 27 regression methods, including failure/replay, concurrent connections, stale snapshots, late commit uncertainty, peak types and unchanged BUY/SELL accounting.

Schemas remain web/paper/tracker 4/3/3 and OHLC manifest 1. No threshold, strategy, dependency or order execution added. +1R/+2R remain advisory review milestones, not broker management instructions. Shared live-MT5 SDK backtesting remains disabled.

Custom checker ledger adapters must implement record_management_check with equivalent atomic acknowledgement semantics; there is no unsafe split-write fallback. A late commit exception may mean the entire observation already persisted: quarantine/reopen and inspect coordinated state rather than blindly retrying. A checker batch across multiple trades is still not one global transaction. Stop all launchers and preserve complete runtime state before replacement. Existing hard-link backup requirements and Windows/Tk/MT5/recovery gates remain.
