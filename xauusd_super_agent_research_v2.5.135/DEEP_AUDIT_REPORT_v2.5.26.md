# Deep maintenance audit — v2.5.26

## Scope / baseline
This pass audits publication/recovery consistency and adjacent stale-output paths rather
than adding trading strategies or estimating profitability. The exact delivered v2.5.25
archive was verified (CRC and 252 payload checksums), SHA-256:
`076ec5561ea6d250bc0195a762dc7aa1d6dcd267dc1e41aa2f87f9f9cbbb77d1`.
Its source baseline passed 695 tests. Reproductions used disposable SQLite databases,
synthetic identities/quotes and controlled I/O failures, not the user's real account.

## Reproduced defects
1. **Mixed snapshot:** injected a setup between the old export's row capture and separate
   analytics query. The exported setup count was 1 while analytics counted 2.
2. **Partial publication:** simulated failure on signals_export.json after the setups file
   was replaced. The setups file contained 3 rows while the signals file remained old.
3. **Clear without invalidation:** clearing DB research yielded 0 stored setups, while the
   previously exported setups file still contained 3 rows and had no guarded invalidation.
4. **Stale packet bypass:** invoked the old _json_packet with connected=False/account mismatch;
   it returned an old-session candidate directly from latest_radar.json. Eight dedicated
   packet endpoints used this helper independently of the cleared in-memory state.
5. **Stale AI source:** the old web AI export returned ok=True despite a disconnected/account-
   blocked state because it ignored that state and read a saved source file.
6. **Text overwrite/interruption:** a frozen clock made two baseline AI exports choose the
   same filename; the second replaced the first. A controlled interrupted write left one
   20-character partial .txt output visible in the destination directory.
These are software/storage reproductions, not proof of any real broker trade incident.

## Corrections
### One authoritative publication
export_to_json captures all setups, the newest 10,000 signals, source counts, ownership
and export state in one IMMEDIATE SQLite transaction. Analytics are derived from those
same setup rows, not a later SQL read. Deterministic timestamp/ID ordering handles ties.
The writer reservation remains held through authoritative and compatibility publication,
serializing cooperating exporters and same-DB mutations/clear across processes.

research_export.json is the only authoritative document. It contains format/build version,
UTC capture time, unique export ID, scope, persistent history UUID, clear epoch, storage
revision, source counts, explicit signal truncation, rows and analytics, plus a SHA-256
checksum over canonical JSON content. Atomic rename exposes a complete old or new file.
The old three files remain labeled non-authoritative mirrors. A failure in them is a
reported warning after authoritative success; the dashboard no longer implies every copy
succeeded. Readers of individual compatibility files still need to compare export IDs;
those files are intentionally not advertised as an atomic set.

### Persistent invalidation and strict reading
Web schema 4 adds immutable export history identity and nonnegative monotonic integer
revision/clear counters. SQL triggers update the revision for every setup/signal/tick
INSERT/UPDATE/DELETE within the mutating transaction. Revision is a change counter, not
an API-call, row, signal, trial or performance count; quote-retention deletes also change it.
Clear increments its epoch in the same transaction as deletes, after a consistent backup.
Failures/rollback recover both rows and counters. Clear retains existing account ownership.

Migration is backed up and transactional, with no row/outcome or owner reassignment.
The initial new counter is 0 even when legacy research already exists. Missing/invalid
current-format state fails closed instead of inventing replacement history metadata.
Checks prevent counter regression, overflow, clear epoch exceeding revision, state deletion
and ordinary REPLACE of the export-state identity. Privileged editors can drop triggers;
these are application safeguards, not administrator-resistant security controls.

read_research_export and GET /api/db/export/snapshot require current-process ownership
verification. They use a bounded 64 MiB read from an opened handle, reject duplicate JSON
keys/non-finite values, verify format/checksum/counts/IDs and recompute analytics from the
contained rows. They compare stored scope/history identity/clear epoch and reject a snapshot
revision ahead of the DB (e.g. older-backup restoration). Later ordinary mutations label the
snapshot HISTORICAL_SNAPSHOT; matching revisions label it MATCHES_STORED_REVISION. Both
return live_market_evidence=False. Validation is at the DB read transaction, not a fresh
broker call, and cannot revoke an already returned or manually copied artifact.

### Completed-cycle live endpoints and AI exports
_json_packet no longer opens disk files. Recognized endpoints copy the completed in-memory
packet under the state lock. Disconnected/errored, stale or future/non-finite timestamps,
missing identity/symbol and absent/non-finite packets fail closed. Broker quote age is capped
at 30 seconds independently of scanner polling age. Publication metadata records the resolved
symbol/account hash, quote timestamp and completed scan count. Packet-specific ready=False
is preserved. Startup cannot expose a previous launch's disk packet as current live output.

The web AI exporter uses the completed in-memory AI snapshot with matching source identity
and symbol, published to state only after the cycle succeeds. Invalidation clears it. Standalone
file-based AI export is still supported but overrides any claimed live publication context with
HISTORICAL_FILE_SOURCE_NOT_LIVE_VERIFIED. Strict JSON rejects duplicate/non-finite source values.
Text files have unique UTC microsecond + UUID names and atomic UTF-8 publication using the
existing bounded Windows rename retry policy. Partial failures preserve old documents and clean
normal temporary files. Abrupt death may retain an orphan; no reader treats it as authoritative.

## Regression evidence
56 new methods cover coherent capture/no second analytics read, compatibility labeling/warnings,
write/rename/finite-data failures, clear and ID reuse, rollback/revision triggers, counter overflow,
state immutability/corruption, history/profile mismatch, older-backup restoration, strict JSON,
checksum/count/analytics consistency, size limits and signal truncation.

Concurrency/recovery tests include an independent DB writer blocked until publication, two
spawned export processes unable to interleave generations, abrupt exit before rename (old
snapshot preserved), after rename (complete new snapshot readable while old mirrors are visibly
non-authoritative), and after uncommitted clear with a deliberately small SQLite cache. The latter
left nonempty WAL frames: reopening recovered all 501 setup rows and original counters, retained
snapshot validity, and allowed a later normal clear to commit and invalidate the export.

Live endpoint/AI tests cover absence of disk fallback, identity and quote freshness, copied
packet isolation, event wrapping, readiness preservation, completed-cache desktop export,
filename uniqueness under a frozen clock, atomic text failure and historical source labeling.
Existing tests changed only for current build/schema expectations. See validation report for
source/packaged suites, Python/JavaScript checks and archive verification.

## Remaining limits / enhancement gate
- Linux synthetic process-exit/SQLite tests are not physical power-loss, real Windows/Tk/MT5,
  Exness quote/fill, antivirus, filesystem ACL/contention or production validation.
- Content checksums are unsigned corruption/consistency checks, not broker authentication or
  protection against someone who can rewrite JSON/checksums/DBs and drop SQL triggers.
- Immutable ownership and explicit legacy adoption remain research-scope controls. Unknown old
  provenance/outcomes are not retroactively validated. No risk/paper/tracker history is reset.
- Single-file export contains setups/signals/analytics, not a full database backup or tick replay.
  Quote resolution still samples boundaries; it is not broker fills, a complete path or live edge.
- Snapshot capture/analytics are in memory. The 64 MiB file cap is not a bound on total capture
  memory or latency; exporting large histories can block scanner writes. Realistic scale/soak
  and resource budgets remain necessary.
- Compatibility mirrors can be stale/partial after failure or abrupt exit; use the guarded bundle.
  Saved files/backups are retained historical artifacts, not dynamically revoked access objects.
- Dedicated live endpoints are freshness-gated, but polling has detection latency and this is
  not a redesign of all legacy /api/state or terminal consumers. Broader consumer freshness/UI
  and whole-cycle multi-file publication remain separate work.
- Do not run mixed software versions or mutate/restore files under active writers. Upgrades require
  stopping all launchers and backing up coordinated DB/tracker/audit state. Physical restore and
  filesystem replacement can evade simple monotonic assumptions if an identical later revision
  is replayed; this is not a cryptographic rollback-prevention system.
- Other scanner side effects before a later cycle failure can still persist; there is no distributed
  transaction across tracker, audit, paper ledger and every research JSON file.

Maintain the strategy-enhancement pause until intended Windows/MT5 shadow validation exercises
restart/scope, stale feed, spread spikes, rollover/DST, reconnect, export/clear contention and recovery.
No automatic order-execution capability was added. This audit does not establish a bug-free build.
