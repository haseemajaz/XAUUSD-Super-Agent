# Deep maintenance audit — v2.5.25

## Scope and baseline
Recovered the exact delivered v2.5.24 archive after workspace rollback. Its SHA-256 was
`dd2c0024be58fa7d6e6b1e335cf5d510dfdefaa8be8bcbc61595935023f44205`.
CRC and all 248 manifest payloads verified; restored baseline passed 664 tests.
This pass targets the previously documented separate web database ownership gap,
not strategy expansion, performance analysis or a complete proof that software is bug-free.

## Reproduced defect
A temporary baseline web database stored an older session's pending BUY setup. A later
synthetic broker-observed quote resolved it as a win; there were no persistent account/symbol
ownership tables to determine whether the sessions had the same research scope. Scanner
identity pinning was only in memory. Process restart could therefore mix scopes silently.
Synthetic reproduction demonstrates the storage gap, not a real broker incident or fill.

## Maintenance correction
### Persistent ownership and process verification
Web schema 3 adds one research_profile row with account-identity SHA-256, exact symbol,
dataset UUID generation, binding timestamp and legacy-adoption flag. No raw account login
is stored in this metadata. Ordinary SQL UPDATE/DELETE/REPLACE ownership changes are blocked.
Bindings are cached by normalized resolved DB path and process ID; rows are checked on
library connection access and again inside guarded read/write transactions. A changed or
missing owner/generation fails closed. Public metadata returns copies, not mutable cache.

A process must verify an already owned database before library/API access. Standard web
startup requires binding even for empty/unowned databases. Each fresh scanner account/quote
observation verifies ownership before frames or persistence. Cycle/feed failure suspends
verification and clears cached live publication. This is based on observed account identity;
it is not broker authentication and cannot rule out an unobserved account switch between polls.

### Legacy adoption without invented provenance
Old setups, signals and ticks are never automatically attributed or rewritten. Any nonempty
unowned web history blocks normal live binding. Operator opt-in via
--adopt-legacy-research-profile creates a consistent pre-bind SQLite backup while holding
an immediate writer reservation, then records the explicit adoption assumption. Backup
failure aborts the transaction. Pre-bind backups are not auto-pruned. An existing owner
cannot be reassigned, including after clear or with the adoption flag. Empty fresh databases
bind without historical adoption. Use isolated installation directories per account/symbol.

### Adjacent guarded paths and schema reporting
Guarded reads/writes cover setups, raw signals, quotes, dedup, pending resolution, analytics,
signals API, exports, backups and clear. Clear removes only research rows and retains the
owner. Analytics/exports carry scope metadata and the adoption label. Unowned offline
library fixtures remain possible but report OFFLINE_UNBOUND rather than live evidence.
APIs now return 503 for unverified/unavailable scope, 400 for invalid signals queries and
500 for other operation failures. The signals endpoint no longer uses unguarded raw SQL.
System status reads the loaded schema version rather than incorrectly reporting 1.
Web schema 2 -> 3 migration has a retained pre-migration backup; incompatible paper/incomplete
current-format files are rejected before schema mutation. Paper ledger/tracker stay at 3.

## Regression evidence
31 new test methods cover:
- Empty binding, restart/rebind, account/symbol mismatches and invalid requests.
- Setup-, signal- and tick-only legacy history; explicit adoption and retained backup.
- Failed adoption backup rollback, non-destructive failure and all public-path guards.
- Clear/backup retention, immutable SQL owner replacement and privileged tamper detection.
- Dataset generation, metadata copy isolation, independent paths, export provenance labels.
- Spawn/fork verification isolation and two processes competing to claim one database.
- Schema-2 migration, no invented owner, wrong database types and malformed metadata.
- Database API statuses, live-state suspension and the actual scanner loop rejecting a
  different owner before frame analysis/writes or publication.
Existing tests were adjusted only for the new schema/version, the administrative migration
connection seam and a mocked binder in the prior full-cycle persistence-failure fixture.
Source/package test and syntax/package validation details are in the validation report.

## Explicit limits / open work
- Linux synthetic tests do not verify actual Windows/Tk/MT5, Exness specifications, file
  locking/antivirus behavior, terminal upgrades, reconnects, DST/rollover or demo fills.
- Hash identifiers and immutable application metadata are not cryptographic broker evidence,
  row-by-row provenance or defense against a privileged SQLite editor who drops triggers.
- Explicit legacy adoption is an operator assertion; historical scopes and outcomes remain
  unverified. No risk/paper/tracker history is reset and no migration invents old ownership.
- The quote boundary resolver still polls sparse observations: it is not an exhaustive tick
  path, real fill model, slippage distribution or evidence of profitability.
- Multi-file exports are not one atomic transaction. Partial valid DB writes can precede a
  later cycle failure. Stored exports are timestamped snapshots, not current account attestations.
- Verification is based on the last scanner observation, not a fresh broker call on every API
  request; disconnect/account-switch detection has the scanner polling latency.
- Cross-process startup/migration while writers are active is not a supported upgrade workflow;
  stop all writers and back up coordinated state. Long broker soak/recovery tests remain open.

## Decision before enhancements
Maintenance baseline only. Keep strategy expansion paused until intended Windows/MT5 demo
shadow validation exercises scope changes/restarts, explicit adoption, backup failure, stale
quotes/frames, spread spikes and reconnects. No automatic order execution was introduced.
