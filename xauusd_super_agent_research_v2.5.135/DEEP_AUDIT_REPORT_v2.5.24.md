# Deep pre-enhancement audit — v2.5.24

## Scope and outcome

Baseline v2.5.23. This pass targets database.py and the web scanner, not the separate
hardened paper ledger. Reproductions and regression tests use temporary SQLite files,
synthetic quote evidence and local process/thread controls. No Windows/Tk/MT5 broker
execution, real trade fills or long-duration production soak was available.

## Reproduced failures

- resolve_setup could overwrite a closed win with a later loss or reopen a terminal
  setup; terminal writes were unconditional and accepted unsafe numeric/status values.
- A future mid-only price row could resolve a setup as a win. Receipt-time or unknown
  bid/ask history was treated as executable evidence without checking future timestamps.
- Newer-schema rejection happened after CREATE TABLE statements. A schema-99 test
  file gained four tables before the initializer refused it.
- Source inspection found bid-bar exits taking precedence over recorded ticks, including
  SELL outcomes without the ask path. Timeout was checked before in-window evidence.
- Active persistence errors could be printed/swallowed while the scanner published a
  healthy cycle; failed DB mutation endpoints returned HTTP 200 error bodies.
- Clear obtained a backup, released its lock, then deleted under a new lock: an
  independent writer could add rows after the backup but before deletion.

## Quote provenance and migration

Web scanner.db advances schema 1 -> 2. Columns received_ts, observed_utc and time_basis
separate host receipt time from broker observation time. Explicit broker observations
use canonical aware UTC/microsecond timestamps and their epoch in ts. A partial unique
index permits one broker-observed quote per canonical observation timestamp.

save_tick accepts keyword-only observed_at; the real scanner passes tick['time'].
Broker mode requires fresh aware timestamp, microsecond-or-coarser resolution, positive
finite uncrossed bid/ask and a matching midpoint. Repeat identical observations no-op;
conflicting values at the same time reject. Freshness is rechecked after acquiring the
write transaction. Timestamp-free calls remain compatible receipt history only.

Migration checks user_version before DDL or journal changes, creates a consistent
SQLite pre-migration backup, adds fields/indexes and updates the version in one write
transaction. Failure rolls back schema/version; backup remains available. Legacy ticks
retain ts unchanged and default to legacy_receipt with no invented broker UTC value.
Historical terminal outcomes are not backfilled, replayed or automatically rewritten.

The time_basis label records the calling interface/evidence basis, not broker
cryptographic authentication, a demo-fill receipt or persistent account ownership.
Privileged database editing can forge metadata; no coordinated-tamper defense is added.

## Conservative sampled outcome resolution

The resolver no longer fetches MT5 OHLC. Bid bars cannot reconstruct SELL ask crossings
or actual TP/SL path order, and switching between bar/tick models could select the wrong
first boundary. Neither legacy mid-only values nor receipt-time rows establish new
executable-side outcomes. The feed argument remains accepted for caller compatibility,
but is not used to infer fills.

Eligible quote observations must occur strictly after setup firing, no later than the
current evaluation time and within the 24-hour window. The stored broker UTC and epoch
must agree; malformed, crossed or missing-sided rows are skipped. BUY uses bid; SELL
uses ask. In-window evidence is processed before timeout, so a delayed resolver does
not discard a boundary already recorded within its declared observation window.

A stop gap uses the actual observed side and corresponding R; target estimates use the
conservative TP limit boundary. R is not prematurely rounded to two decimals. Excursions
include the observed exit tick (and are stored as price distances, not R). The legacy
bars_to_exit column contains valid observed-tick count for method sampled_bid_ask;
it does not represent the number of OHLC bars for this method. Timeout exits are
censored at the declared window cutoff, not invented wins/losses.

These remain sparse polled observations: an unseen earlier stop/target between scans
cannot be reconstructed. Stored quotes are retained for 24 hours, so earlier missing
history cannot be recovered. No real entry fill, slippage/commission/cost distribution,
actual limit-order receipt, complete tick path or broker/demo execution is established.
Outcome resolution_model/UI warnings explicitly qualify this. Legacy/manual outcomes
remain included in historical summaries but are counted as unrevalidated model evidence;
they must not be treated as newly certified performance or calibration observations.

## Terminal integrity and input checks

Resolution validates terminal labels, finite/nonboolean exit/R/excursion fields,
nonnegative genuine observation counts, aware chronology and stored directional geometry.
Win/loss returns must match the reported exit and cross the relevant boundary. Final
exit distance cannot be absent from recorded excursions. Only outcome='pending' rows
can transition, under BEGIN IMMEDIATE; concurrent/repeated terminal writes no-op.

Invalid/future pending setup geometry/timing/timeframe is marked error with zero R,
not a fabricated win/loss. Error rows are exposed separately and excluded from resolved
win/loss statistics. Error timestamps cannot be future-dated. Setup/signal writes reject
nonfinite/boolean fields, wrong-side geometry, direction/side mismatch and R:R unrelated
to the actual levels; actual one/two-decimal displayed R:R formats is tolerated, while
stored geometry uses full precision. Existing strategy/confluence thresholds are unchanged.

Setup dedup remains the established 900-second/entry-proximity policy, but its check and
insert now share the write transaction. Independent processes cannot both pass an old
read-only precheck and insert duplicates. Explicit no-new-row results are respected.
New write paths close/rollback connections on exceptions.

## Failure visibility and clear/backup consistency

Active DB write failures now propagate into scanner invalidation instead of publishing
a successful live cycle. Setup-saver failures are not print-only. Failed export/clear
mutations return HTTP 500, unavailable DB HTTP 503, and malformed/nonmapping clear
confirmation is HTTP 400 with no deletion. Optional DB-unavailable startup behavior
is still distinct from an active writer failure; this is not whole-application certification.

Clear acquires a SQLite writer reservation before backing up. A separate read connection
copies the frozen committed snapshot; only then are generated tables/sequence counters
deleted in the writer transaction. Independent writers wait until clear commits, and
new observations after commit are not swept into the deleted-but-unbacked gap. Backup
failure prevents deletion. Retention/fs permission failures are surfaced; filesystem
backup/pruning is not itself a rollbackable multi-file transaction.

The scanner's whole analytical cycle is not a single database/filesystem transaction.
Some valid signal rows or timestamped exports can exist before a later phase fails.
Saved exports remain separate timestamped files; an authorized clear does not atomically
rewrite all of them. Regenerate/recheck files when consuming them after a clear or failure.

## Upgrade boundaries

- Stop every writer and preserve coordinated state/configuration backups. Web schema
  migration backup names are scanner_pre_migration_v1_*.db (or v0 for unversioned history).
- Paper ledger and FVG tracker remain schema 3; their audit-path binding, live approval
  and recovery contracts are unchanged. Preserve the absolute audit binding.
- Do not mix/downgrade old/new writers or relabel receipt history as observed quotes.
- Pending older setups may stay pending/expire when qualified observations are absent.
  That is preferable to inventing executable outcomes from unknown data.
- Web research DB still lacks persistent account/symbol ownership across restarts;
  the scanner pins only its current session. Use isolated directories per account/
  symbol and reconcile unknown legacy scope before trusting histories.
- Do not delete risk/history merely to bypass validation. Clear is explicitly authorized
  research-table maintenance, not an automatic remedy for data-quality errors.

## Validation and remaining gates

664/664 source/package tests, including 48 new regressions:

- Immutable terminal writes, valid geometry/R/exit chronology/count/excursion semantics.
- Future, pre-entry, post-horizon, mid-only, legacy/receipt, crossed, naive and mismatched
  quote evidence; correct bid/ask sides; stop gaps; conservative targets; late timeout.
- Separate observation/receipt timestamps, quote idempotency/conflicts, raw signal/setup
  checks, microsecond contract, invalid pending data and research-model labeling.
- Actual Pattern.rr one-decimal output and the real server packet builder persist
  successfully with full geometry precision; nearby invented R:R formats are rejected.
- Three independent-process setup writers yield one deduplicated setup.
- Real independent writer blocked through backup/clear, backup failure leaves data,
  write failure closes/rolls back, future schema unchanged and migration failure atomic.
- Actual web loop with a forced DB failure clears publication and does not count success;
  AST endpoint tests verify error HTTP statuses and clear confirmation safety.
- Earlier paper/tracker concurrency/recovery/identity regressions retained.

Python/JavaScript syntax and archive/member/SHA checks are recorded separately. Windows/
MT5 schema-upgrade, filesystem/antivirus contention, market reopen/DST, real fills,
long-volume lookup/storage/retention cost and concurrent soak remain unvalidated.
Persistent web ownership, full broker tick capture, execution-cost calibration and
coordinated audit retention/relocation/partial-tail handling remain separate gates.
No claim of zero bugs, profitability, physical power-loss certification or production readiness.
