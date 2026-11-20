# Changelog — v2.5.50

Maintenance-only executable price-mark excursion floors.

- WIN/LOSS/EXPIRED closures merge the final executable gross mark into MFE/MAE, even if the caller omits or understates final extrema. BUY/SELL and gap exits use stored executable entry and initial stop distance.
- Both legacy update_check and atomic record_management_check merge the current price-derived floor before storing row/check evidence. Existing management thresholds use the resulting merged MFE; the legacy boolean API still creates no implicit milestone events.
- Monitoring now shares normal closure's native stored geometry, opening-time ordering and finite gross-mark validation, instead of trusting arbitrary supplied peaks despite corrupt geometry/time.
- Larger valid persisted or supplied extrema remain. Relative tolerance 1e-10 and zero absolute tolerance prevent roundoff-only peak churn without dropping genuinely tiny nonzero marks.
- Legacy NULL peaks still start at zero, but no longer remain zero when an accepted price proves a nonzero excursion.
- ERROR closure retains corrupt evidence/null audit metadata; sentinel/error prices do not manufacture normal excursions. EXPIRED remains censored, including positive/negative/zero final marks.
- Row/check, watermark, milestones and closure outbox retain their existing transactional boundaries, rollback/replay and uncertain-commit quarantine.
- Added 32 regression methods. Two old expected values were tightened to include the known exit observation: -1R exit MAE is 1R rather than 0.4R; +4R exit MFE is 4R rather than a missing-history zero. No tests were removed or disabled.

Schemas remain web/paper/tracker 4/3/3; OHLC manifest 1. No strategy, signal threshold, dependency or order-execution addition.

Compatibility: direct monitoring adapters must now provide usable persisted geometry/time and finite marks. Higher supplied extrema remain caller evidence, not independently authenticated path history. These floors do not reconstruct unseen prices or establish stop/target/horizon fill provenance. Stored final EXPIRED excursions include the censored final observation, not necessarily pre-horizon maxima. Historical rows are not bulk repaired. Preserve coordinated runtime data and stop all launchers before upgrading. Windows/Tk/MT5, sustained contention, forced-kill/WAL recovery and intended-broker demo-shadow tests remain pre-enhancement gates.
