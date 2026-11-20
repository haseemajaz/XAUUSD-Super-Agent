# Deep audit — v2.5.50

## Scope and reproduction

Bounded audit of persisted MFE/MAE and advisory milestone accounting in normal paper closures, legacy monitoring and atomic monitoring. Only synthetic temporary SQLite ledgers were used; no broker/production account data was accessed or altered.

Against v2.5.49 the 32 new methods produced 24 failures and 8 passes, with no errors/skips. These are regression outcomes, not 24 independent bugs. A coherent +4R WIN closure with omitted peaks persisted MFE=0; a -3R gap LOSS could persist MAE=0. Direct monitoring at +2R could retain zero MFE and omit otherwise eligible review milestones. A supplied mark with reversed geometry, pre-opening time or computed R overflow was not independently blocked by monitoring.

## Changes

### Minimum evidence from accepted price

The existing gross mark is computed from stored executable entry and initial risk:

- BUY: (price - entry) / abs(entry - stop_loss).
- SELL: (entry - price) / abs(entry - stop_loss).

An accepted normal observation proves a minimum favorable excursion max(0, mark_r) and adverse excursion max(0, -mark_r). Monitoring and WIN/LOSS/EXPIRED closure merge these floors with larger valid stored and supplied extrema. Missing or understated supplied peaks cannot erase the observation. Actual computed mark, not tolerance-adjusted caller pnl_r, drives the floor.

Relative equivalence tolerance 1e-10 with zero absolute tolerance avoids churning historical 2.2 into 2.200000000000003 for the same price arithmetic. Nonzero marks are never treated as zero through an absolute tolerance. A peak may differ from the exact calculated floor only within this documented relative tolerance.

### Shared validity and time handling

A shared gross-mark helper validates native finite positive stored levels and exact BUY/SELL geometry, finite computed R and opening/observation ordering. Monitoring now enforces the same boundary as normal closure. Legacy naive opening stamps explicitly mean UTC; aware offsets normalize. Timestamp-free observations use the captured processing timestamp. That timestamp is reused in the check row; normal closure still separates processing time from supplied quote observation.

### Transactional and reporting behavior

Legacy update_check still returns a boolean without implicit management events. Atomic record_management_check uses merged MFE for +1R/+2R advisory milestones, preserving one owned transaction and post-commit acknowledgement. Stale/closed quote no-ops precede the new mark inference. Normal closure floors appear identically in the trade row and closure audit payload. Outbox/watermark failures roll back inferred values; same-quote replay remains possible after verified rollback. Late commit exceptions may already persist consistent evidence but quarantine the instance and return no success.

ERROR closure does not infer excursions from sentinel prices or corrupt data. Prior corrupt-value retention and null/flagged audit metadata remain. EXPIRED final marks remain censored and do not become WIN/LOSS; the final expiry observation contributes to the stored lifetime record, not a guarantee of within-horizon excursion.

## Characterization-test updates

The first complete run passed 1,479 of 1,481 methods and identified exactly two obsolete inherited values:

1. Recovery close at -1R retained MFE=1.5R but previously expected MAE=0.4R. The assertion now requires MAE=1R, the minimum proved by the exit.
2. Legacy NULL peaks on a +4R exit previously expected MFE=0. The assertion now requires row/audit MFE=4R and MAE=0.

These expectations were tightened to known price evidence. No tests were removed, skipped or weakened to conceal failures. Current-version assertions alone were otherwise advanced. Full final-source, clean-stage and extracted-archive outcomes accompany the release.

## Limits and remaining gates

- Floors are not a complete path reconstruction. Larger stored/supplied peaks remain caller evidence; neither their provenance nor unseen prices are authenticated here.
- Manual exits remain valid; no stop/target-hit requirement, order execution or strategy expansion was added. Gross price-based R excludes fees/swaps/commissions.
- A final EXPIRED mark can occur after the horizon. Do not interpret these lifetime extrema as pre-horizon maxima or resolved performance evidence.
- Historical closures are not automatically repaired. Corrupt ERROR rows may intentionally retain non-JSON-safe source values and must not be ordinary performance evidence.
- Schemas unchanged: web/paper/tracker 4/3/3; OHLC manifest 1. Existing custom-adapter, hard-link backup, quarantine and shared live-MT5 SDK restrictions remain.
- Atomicity is per managed observation/closure, not an entire tick batch or cross-file audit/risk transaction.
- Native Windows/Python 3.12/Tk/MT5, sustained scanner/checker concurrency, forced shutdown/WAL/coordinated restore and intended-broker demo-shadow validation remain enhancement gates. Local synthetic passes do not certify actual broker fills or profitability.
