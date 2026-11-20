# Deep audit — v2.5.47

## Scope and confirmed defects

Reviewed monitoring updates and advisory milestone persistence in the paper checker, including failures between writes and stale open-trade snapshots. Experiments used real temporary SQLite databases, controlled exceptions and two independent connections/threads. No broker orders or production account history were involved.

The prior checker committed update_check before separately committing each +1R/+2R event. A failed first event insert left the price/check/peak/watermark committed, and replaying the identical quote was rejected as a duplicate before the missing milestone could be recovered. A standalone baseline reproduction left counts (checks, events, watermarks)=(1,0,1), then returned [] on same-quote replay with those counts unchanged. Failing the second event could additionally leave the first milestone committed without the second.

Eligibility used mfe calculated from the originally read open-trade row. Another connection could increase the persisted peak after that read but before the later observation was accepted. The ledger merged peaks correctly, yet the checker could miss eligibility because its local stale peak was lower.

The direct ledger update boundary also accepted corrupt stored peaks. Nonfinite values could propagate, and negative values could be silently healed by MAX. Python-parseable text illustrates a separate SQLite type-ordering hazard: native TEXT '1_0' parses as 10 in Python but SQLite MAX with a requested numeric 20 retains the TEXT. A standalone baseline reproduction confirmed it remained '1_0'. Native stored numeric type validation is therefore necessary, not just float conversion.

## Fix and compatibility

A single owned BEGIN IMMEDIATE transaction now accepts the monitoring observation, validates existing peaks, merges price/MFE/MAE, writes its check and watermark and inserts newly eligible advisory events. A shared event insert helper never commits/nests a transaction. Thresholds, event names and review wording are unchanged.

Milestone decisions use the merged persisted MFE read inside the reservation. Events remain one-per-trade/type. A frozen PaperCheck acknowledgement returns updated plus an immutable tuple of newly inserted event types only after commit exits successfully. Rejected/stale/duplicate/closed observations return updated=False and an empty tuple, producing no monitor or milestone success event.

Legacy update_check delegates to the same validated core but returns bool and does not implicitly create milestones. Public add_event_once still owns its transaction. Existing peaks must be native int/float, finite and nonnegative; documented legacy NULL-as-zero is retained. Invalid persisted values are not rewritten by the failed update. This does not authenticate caller-supplied peak provenance or automatically repair corrupted historical rows.

TradeChecker consumes record_management_check rather than split update/event calls. Custom ledger adapters must implement equivalent atomic acknowledgement semantics; unsafe fallback to old split writes is deliberately absent. Built-in callers and old direct update_check tests remain supported.

## Regression evidence

27 new methods cover failure at first/second milestone, same-quote replay, persisted-peak stale snapshot handling, retained adverse peak, exact/below thresholds, deduplication, simultaneous independent connections, close after snapshot, interrupts, watermark failure, commit before/after persistence, infinity/negative/NaN/text peak corruption, legacy NULL/boolean API, frozen acknowledgement, a single commit and SELL ask-side accounting.

Against v2.5.46: 13 assertion failures, 1 helper-API skip and 13 passes across 27 methods. These are test outcomes, not 13 independent bug counts. The skipped method tests the new acknowledgement API absent from the baseline; failure/replay and stale-snapshot regressions run on both versions. All 1,393 current source tests passed. No inherited behavioral assertions were relaxed; current-build expectations advanced to 2.5.47. Syntax/clean staging/extracted archive evidence is recorded separately.

## Limits and pre-enhancement gates

- Atomicity is per monitoring observation/trade, not the entire multi-trade tick batch. A later trade failure can follow earlier durable observations. Inspect coordinated state/outbox and do not assume an exception rolled back every trade.
- A late commit error can leave the whole check/milestone unit persisted. Existing quarantine requires explicit reopen/inspection; no successful acknowledgement is manufactured. Same-quote replay recovery here is for a verified successful rollback, not proof of unknown commit outcome.
- Milestone events remain durable SQLite trade_events; this pass does not add audit-outbox delivery, exactly-once console notifications, source authentication or an atomic cross-file audit/risk transaction.
- Caller-supplied peaks are trusted numeric inputs, not independently reconstructed broker path evidence. Legacy direct updates may omit milestones; the next accepted management check can evaluate the persisted historical peak. No backfill is emitted for a rejected duplicate observation.
- Corrupted peak rows can require deliberate operator review rather than automatic healing/closure. This pass prevents further valid-looking check propagation; it does not certify recovery for arbitrary hand-edited schemas/triggers or every corrupted close path.
- Concurrency regressions use two local connections/threads; they are not sustained contention, every process schedule, performance or hardware power-loss certification. Native cleanup/quarantine remains best effort and per instance.
- Custom adapters need the new atomic checker API. Legacy boolean update_check and explicit event APIs remain, but combining them manually is not equivalent to the managed atomic workflow.
- Existing trusted local/same-filesystem hard-link backup requirements remain. Hidden stages are not completed backups or automatic restore inputs. Structural checks are not coordinated lineage/audit/outbox/risk authentication.
- Native Windows/Python 3.12/Tk/MT5, reconnect/stale/rollover/DST behavior, sustained scanner/checker/server soak, forced-kill/WAL/coordinated restore and intended broker demo-shadow comparison remain outstanding before strategy enhancements.

Schemas stay web/paper/tracker 4/3/3 and OHLC manifest 1. No new dependency, strategy/threshold expansion, order execution or production certification. No claim that all possible bugs are removed. Stop all launchers and preserve complete coordinated state before replacement. Shared live-MT5 SDK backtesting remains disabled.
