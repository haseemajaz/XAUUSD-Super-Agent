# v2.5.22 — Transactional admission evidence and stable decision lineage

Baseline v2.5.21. Maintenance only; no new strategy or order execution.

- Add explicit live_tick evidence to record_signal. Validate broker timestamp, symbol,
  bid/ask, finite positive prices and uncrossed geometry; reserve ledger_live_quote
  metadata and pin its freshness policy to 30 seconds.
- Require broker evidence for new approved records in bound runtime profiles. Recheck
  it after acquiring the SQLite write lock, not only before entering the operation.
- Validate persisted live evidence and signal timestamp/timeframe inside admission.
  Reject missing legacy live evidence, expired/future signal timestamps and malformed
  quote snapshots. Persist final denial and audit intent in the same transaction.
- Recheck immediately after portfolio evaluation, before inserting a paper trade.
  Block session/day rollover so old portfolio limits are not carried into a new period.
- Make duplicate admission read-only once a trade exists, whether open or closed:
  return no new trade while retaining the original admission context and audit packet.
- Freeze persisted signal decision/approval/levels once a trade exists. Continue to
  allow explicit re-decisions for pending signals only.
- Reject NumPy boolean values in ledger numeric fields and submicrosecond decision
  quote timestamps, matching the existing trade-quote watermark precision contract.
- Pass the observed tick from the desktop scanner; update mock/profile fixtures for
  the stricter persistence API without weakening earlier checks.

Validation: 576/576 source and packaged-copy tests, including 39 new regressions.
SQLite lock waits are real; clock aging and broker observations are synthetic.
Python/JavaScript syntax, archive CRC and payload checksums verified separately.

Ledger/tracker remain schema 3. No automatic reconstruction of old overwritten
approval snapshots. Unbound quote-free library calls remain offline-compatible,
not live-certified. Absolute audit-path binding and recovery protocol unchanged.
