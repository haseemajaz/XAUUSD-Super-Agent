# v2.5.24 — Web quote provenance and immutable research outcomes

Baseline v2.5.23. Maintenance only; no strategies or automatic order execution.

- Check schema version before DDL/journal changes; reject future schemas without
  creating tables. Migrate web schema 1 -> 2 transactionally after a consistent backup.
- Persist broker observation UTC/epoch separately from host receipt time. Legacy rows
  are labeled legacy_receipt; timestamp-free callers produce receipt_time_only history.
- Validate broker bid/ask/midpoint/timestamp quality after lock acquisition, deduplicate
  repeated observations, and reject conflicting quotes at the same timestamp.
- Resolve pending web setups only from eligible broker-stamped bid/ask observations.
  Remove MT5 bid-bar inference and mid/receipt legacy fallback. Enforce chronological,
  pre-entry/future/horizon bounds and correct BUY bid / SELL ask exit sides.
- Examine in-window observations before expiration. Stops use observed gap prices;
  targets use conservative limit boundaries. Preserve full-precision R and final
  excursions; sampled observations are explicitly not broker fills/full tick replay.
- Validate terminal status/geometry/return/time/excursions; update only pending rows.
  Unknown/malformed/future setup evidence becomes an excluded data error, not a win/loss.
- Validate raw signal/setup numeric fields, direction/side agreement and R:R geometry.
  Perform setup dedup inside BEGIN IMMEDIATE; preserve existing selection thresholds.
- Propagate active persistence failures to scanner invalidation; return HTTP 500/503
  for failed/unavailable DB mutations, and reject nonmapping clear confirmation.
- Reserve writers before clear backup, using a separate read connection for the
  frozen committed snapshot; backup failure prevents deletion. Close/rollback new
  write and migration connections reliably on exceptions.
- Clarify dashboard/docs: sampled research outcomes, legacy outcomes not revalidated,
  observed/receipt timestamp basis, explicit clear/backup behavior, no admin-run advice.

Validation: 664/664 source and packaged-copy tests, 48 new. Real independent-process
setup dedup, a real SQLite writer blocked across backup/clear, controlled migration
failure, synthetic bid/ask chronology and actual scanner-loop failure path covered.

Web schema becomes 2; paper/tracker remain 3. Existing histories are preserved, not
backfilled/rewritten as real executions. Isolate web DB by account/symbol; persistent
ownership and production-scale performance remain separate prerequisites.
