# v2.5.18 — Related integration integrity fixes

Baseline: v2.5.17. Maintenance only; no new strategies or order-execution feature.

- Clear previous best-trade levels and context when a current scan becomes empty.
- Check broker timestamp age before displaying LIVE/current signal panels. Empty
  quotes and scanner exceptions immediately invalidate desktop live buffers;
  historical alerts remain history. Missing account/price labels are explicit.
- Log/show refresh failures instead of swallowing them; stop scheduling callbacks
  on destroyed windows. Report GUI startup failure through a readiness handshake,
  fall back to console scanning, and cancel late construction after timeout.
- Resolve tracker reads and writes through the same installation path. Missing
  state is distinct from corrupt JSON, duplicate keys, permission/I/O failure,
  malformed records, and unsupported schemas; invalid state fails closed.
- Preserve full FVG zone/entry-model prices instead of rounding to cents. Track
  identities from canonical UTC formation time and exact source float geometry.
- Migrate valid legacy tracker records to JSON schema 2 with a verified byte-copy
  backup and legacy_id links. Reject conflicting backup evidence; do not reset state.
- Validate tracker packet shape, zone geometry, duplicate zones, cycle count,
  lifecycle/inversion types, aware timestamps and separate state/events paths before
  modifying files. Normalize formation-time offset aliases to one identity.
- Separate alert cooldown inspection from registration. The live scanner disables
  filter-level predecision dedup and reserves cooldown only after paper admission
  and successful audit-outbox flush. Cooldowns use monotonic time and valid settings.
- Remove duplicate scanner logging: fire_alert remains the single signal-log call.
  Signal logs use the installation's logs directory rather than shell cwd.
- Keep HTF candle collection side-effect free; persist collected frames only after
  the account recheck, without the previous duplicate HTF writes.
- Broken resistance/support levels no longer generate reversal setups beyond the
  wrong side of their level. Preserve SR source pivot precision. Reject impossible,
  nonfinite or boolean pattern geometry before directional scoring/filtering/export.

Validation: 440/440 tests (43 new); new coverage includes independent GUI widgets,
startup/error/freshness boundaries, tracker migration/path/corruption/precision,
blocked/successful/publication-failed cooldown paths, real analytical-builder and
strict export roundtrip. Windows/Tk/MT5 remains unavailable for actual execution.
Paper ledger schema remains 3; tracker JSON schema becomes 2. Keep coordinated
backups and do not mix old/new writers. Remaining non-atomic tracker event delivery,
research persistence degradation, sampled fills and broker validation limitations
are detailed in DEEP_AUDIT_REPORT_v2.5.18.md.
