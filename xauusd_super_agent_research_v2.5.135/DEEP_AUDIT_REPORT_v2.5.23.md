# Deep pre-enhancement audit — v2.5.23

## Outcome and scope

Baseline v2.5.22. This pass examines semantic identity, historical candle correction,
complete evaluation replacement and audit consistency. It fixes local reproductions
without adding strategies or automatic order execution. Real Windows/Tk/MT5 feeds,
actual broker revisions/demo fills and long-duration production soaks were unavailable.

## Baseline reproductions

1. Record/admit an unbound paper signal at an aware UTC timestamp, then re-record/admit
   the same instant at UTC+05:00. Baseline hashes the timestamp's text, yielding two
   IDs and two trades. UTC aliases were treated as different economic identities.
2. Record a candle, then submit a corrected close/volume with revised logic. Baseline
   INSERT OR IGNORE retains the old OHLCV while INSERT OR REPLACE changes the logic.
   Example: corrected close 100.8/volume 12 still stores 100.0/10, paired with new logic.
3. An evaluation removed from a later complete set remains stored because the baseline
   only replaces names present in the new list.
4. The same candle instant submitted in two timezone representations produces two rows.

## Fixes

### Structured UTC signal identity with legacy preservation

New candidate IDs hash a versioned JSON tuple: symbol, timeframe, normalized UTC
instant, pattern name and side. Timestamps require awareness and microsecond precision
or coarser. Structured encoding is unambiguous even when a string field contains the
old separator. This is a content identifier, not authentication of broker origin.

record_signal and admission resolve semantic identity under the SQLite write transaction.
Timestamp candidates are narrowed using SQLite normalized instants, then compared at
exact Python microsecond precision. Equal UTC instants match regardless of offset;
nearby distinct microseconds remain separate. Ambiguous DST folds map to separate UTC
instants rather than being collapsed into one local-clock label.

One matching legacy signal retains its existing ID. Pending re-decisions can normalize
its data_time representation without changing the ID; admitted rows remain immutable
under v2.5.22 behavior. Trade/outbox/audit references are not bulk-retagged. Admission
validates the supplied ID against the resolved semantic identity, not just a hash of
the caller's timestamp spelling. Use record_signal's returned ID. make_signal_id is
only the new canonical candidate and may differ from the retained legacy row ID.

Multiple matching legacy rows fail closed. Corrupt, naive or submicrosecond candidate
history is not guessed into UTC or silently rounded. A canonical ID occupied by a
conflicting identity is not upserted over. These errors leave rows/trades untouched
and require explicit reconciliation. No blanket cleanup/merge or inferred rollback of
previously opened duplicate trades is performed.

### Atomic candle correction and complete logic replacement

Candle identity is likewise symbol + timeframe + exact aware UTC open instant.
A single matching legacy row preserves its integer ID and existing logic foreign keys;
new rows use canonical UTC timestamp text. Equivalent aliases are no-ops when content
is unchanged. Multiple matching legacy candles fail closed without choosing a winner.

A correction updates supplied OHLCV, close time and derived body/range/wicks/bullish
features, removes the old evaluation set and inserts the validated complete new set
inside BEGIN IMMEDIATE. Empty means intentionally clear all evaluations. Identical
content or merely reordered evaluations leaves the row's recorded_utc untouched.

Any changed candle/logic snapshot enqueues candle_revision audit intent in the same
transaction, preserving the before/after row and before/after complete logic sets.
The existing durable outbox supplies idempotent publication. Audit enqueue failure
rolls back candle and logic together. Initial candle insertion does not create a
revision event; the journal records changes to already-persisted observations.

The caller still supplies evaluations, including rules dependent on previous candles.
The ledger validates and stores the complete snapshot but cannot independently prove
that arbitrary caller evaluations were computed from the correct context. The standard
scanner computes them from its validated frame. Audit revision_basis explicitly marks
caller-supplied evidence rather than asserting broker authentication.

Correcting historical candle observations does not revise existing paper entry/stop/
target plans, trade outcomes or previously delivered signal/audit packets. Those remain
frozen evidence. Re-running historical research on corrected data can change its result;
the v2.5.21 full-frame research identity already prevents reusing a mismatched cache.

### Input boundary checks

Candle writes require a known timeframe, nonempty symbol, aware microsecond-or-coarser
open/close instants, close after open, finite positive valid OHLC geometry and finite
nonnegative volume. Missing Volume defaults to zero; an explicitly invalid/None Volume
is rejected. Python/NumPy booleans cannot masquerade as numeric prices/volume/scores.
Evaluation names must be unique nonempty strings; matches boolean; heuristic scores
finite in [0,1]; reasons text. These are heuristic strengths, not calibrated probabilities.
A bound ledger rejects candles for a different symbol.

This historical API does not impose today's freshness or a guessed broker session
calendar. Open/close ordering is checked, but no new duration/DST trading-calendar rule
is inferred. Standard live readiness continues to enforce the conservative v2.5.21
nominal-closure policy before reaching persistence.

## Compatibility and upgrade

- Ledger/tracker remain schema 3. Two nonunique lookup indexes are additive; no table
  migration, whole-database normalization or automatic duplicate merge.
- New canonical ID format is versioned separately from the maintenance release.
  Existing IDs remain authoritative when one semantic match exists.
- Stop all writers; preserve coordinated backups, risk history and absolute audit-path
  binding. Do not mix or downgrade writers: old programs do not honor semantic lookup.
- Preexisting ambiguous/corrupt identity rows need manual review against trades and
  original outbox/audit evidence. Do not delete risk history just to bypass a block.
- Some corrupt-identity admission calls now raise before any decision can safely be
  inferred, rather than returning a denial snapshot. No trade opens in either case.
- New signal/candle identity rejects submicrosecond precision rather than truncating it.
  MT5's normal closed-bar timestamps are coarser; other adapters must respect the contract.

## Validation

616 tests pass, including 40 new regressions:

- Offset aliases share signal identity; pending re-decision and repeat admission retain
  one row/trade. Python/pandas equivalence, distinct microseconds and DST folds covered.
- Structured ID encoding avoids an old delimiter collision; side/symbol/timeframe/name
  remain identity fields. Naive/empty/submicrosecond inputs fail before writes.
- Single legacy UTC/offset IDs retained through record/admit/repeat/close/audit delivery.
  Ambiguous duplicates, unsafe times and occupied conflicting IDs do not mutate history.
- Four independent processes with different offsets create one signal and one trade.
- Corrected OHLCV/derived fields align with real candle logic; removed and empty complete
  sets replace rather than accumulate. Equivalent/reordered observations are no-ops.
- Candle revision before/after evidence is durable/idempotent; forced audit enqueue failure
  restores both original row and original logic. Invalid/generator-failed input does not
  partially write. Legacy candle IDs/foreign keys retained; duplicate aliases blocked.
- Candle symbol/profile, time order, finite fields, booleans, score range and concurrent
  alias writers validated. Earlier quote/portfolio/recovery regressions remain intact.

Source and packaged suites, Python AST/compilation, JavaScript syntax and ZIP/member/SHA
checks are recorded separately. Process tests ran on Linux, not Windows/NTFS or a broker.

## Remaining gates before enhancements

1. Windows/MT5 shadow tests for actual candle revisions, timezone conversion, reconnects,
   nominal daily/weekly cutoffs, rollover/DST and slow broker/account calls.
2. Review any preexisting duplicate or overwritten history before trusting approval/trade
   summaries. This release does not invent or reconstruct missing historical evidence.
3. Measure long-history lookup/index build cost and audit growth. Grouped normalized-time
   queries and revision evidence can increase I/O; production-scale behavior is unbenchmarked.
4. Concurrent scanner/checker soak, shutdown/WAL recovery and NTFS/antivirus contention
   on the intended installation; physical power loss is not certified.
5. Coordinated receipt retention, audit relocation and partial-tail forensics remain open.
6. Frozen-signal bid/ask replay and demo-fill comparison remain necessary. Theoretical
   FVG research omits empirical execution costs; no profitability or production claim.
7. No atomic broker transaction/multi-file snapshot, authenticated quote origin or
   defense against a privileged coordinated database/audit rewrite is added.
