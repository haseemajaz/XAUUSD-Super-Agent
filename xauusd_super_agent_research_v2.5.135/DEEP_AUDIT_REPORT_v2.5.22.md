# Deep pre-enhancement audit — v2.5.22

## Outcome and scope

Baseline v2.5.21. This pass inspected decision persistence, transactional admission,
concurrency and audit lineage. It fixes reproduced paper-ledger defects without adding
strategies or automatic order execution. The validations below run locally on Linux
with synthetic broker observations; real Windows/Tk/MT5 execution remains untested.

## Reproduced baseline failures

1. Bind a runtime profile, record an approved plan without broker evidence, age its
   created_utc to 2020 and call admission: baseline still opens a paper trade. A scanner
   quote check outside a SQLite transaction also cannot account for lock/evaluation delay.
2. Admit a signal, then call admission again: baseline rewrites paper_admission to
   admitted=False / "Signal already has a paper trade", adding another audit decision
   although the original trade exists and was legitimately admitted.
3. Re-record that signal with a blocked plan: baseline overwrites the signal approval
   and context underlying an existing trade. Pending re-decisions and frozen trade
   lineage were not distinguished.

## Fixes

### Bound broker observation and in-transaction freshness

record_signal now accepts keyword-only live_tick. When supplied, it captures symbol,
bid/ask and the actual broker timestamp under reserved ledger_live_quote metadata.
Timestamp awareness, matching symbol, positive finite uncrossed prices and a fixed
BROKER_QUOTE_30S_V1 policy are enforced. Quote timestamps require microsecond
resolution or coarser rather than silently losing nanoseconds on a JSON/SQLite round trip.
NumPy booleans are rejected alongside Python booleans in ledger numeric fields.

A new approved record in a bound runtime profile requires live_tick. Quote freshness
is checked again after acquiring BEGIN IMMEDIATE, so a pre-lock check cannot authorize
a write using an expired quote. Pending live admission validates the persisted quote
inside that transaction, along with an aware nonfuture/nonexpired signal timestamp
and supported timeframe. Signal age reuses lifecycle TIMEFRAME_SECONDS/MAX_AGE_BARS;
this does not add a new strategy score, live R:R threshold or entry-price heuristic.

A second check follows portfolio evaluation immediately before the trade INSERT.
Session/day rollover blocks admission and requests re-evaluation rather than using
limits calculated for an earlier period. Final opening/session time is captured at
this boundary. Invalid/expired live evidence yields a persisted paper-admission denial
and durable signal-decision audit intent atomically; an audit-queue failure rolls back.

The original outside-the-transaction scanner checks remain. The scanner now passes
its observed tick to persistence; this is evidence binding, not a fresh broker call
inside SQLite. Neither the database nor these timestamps authenticate the broker,
prevent a privileged database editor from forging evidence, or make broker/account
reads atomic. Quotes can still move within the allowed 30-second observation window.

### Preserve admitted decision lineage

record_signal validates its inputs/runtime context, then no-ops rather than upserting
a signal when any associated trade already exists. It does not rewrite original
approval, sizing/levels, generation time or admission context. Both open and closed
trades retain their original linkage. Pending signals without a trade can still be
explicitly re-decided; a refreshed quote can replace an expired pending approval.

After validating identity and the bound plan, repeated admission returns trade_id=None
with the original context, without portfolio reevaluation, context rewrites or another
audit decision. None means "no new trade", not that the original admission is revoked.
Expired original quote evidence does not retrospectively cancel an already admitted
trade. Existing plan-binding checks still reject changed plans. Atomic SQLite admission
continues to enforce shared open-risk limits across connections/processes.

## Compatibility and upgrade

- Ledger and tracker remain schema 3; no table migration or historical backfill.
- ledger_live_quote is reserved; callers cannot supply fabricated snapshots through
  the context argument. They must pass live_tick explicitly.
- Bound live pending records from older builds without quote evidence are denied and
  require explicit current-data re-decision. No old created_utc or prior-only approval
  is silently interpreted as broker evidence.
- Unbound library calls without quote metadata retain offline/historical compatibility.
  They do not receive the new live quote/signal-age gate and must not be represented
  as live-qualified approval. Explicit quote evidence opts them into those checks.
- Invalid or changed inputs can raise even when an existing-trade write would otherwise
  be a no-op; no invalid field is silently normalized into the admitted snapshot.
- Previously overwritten historical signal contexts are not automatically reconstructed.
  Compare affected records against original outbox/audit evidence before interpreting
  historical approval counts. Later builds cannot recreate lost facts by inference.
- Stop all writers and back up coordinated ledger, tracker, audit, risk and configuration
  state. Preserve the v2.5.20 absolute audit-path binding; use one live launcher per directory.

## Validation

576 tests pass, including 39 new admission/lineage regressions:

- Actual SQLite write-lock contention during record and admission, with controlled
  quote aging past 30 seconds before release; no stale write/open occurs.
- Slow portfolio evaluation: quote expiry and signal lifecycle expiry before INSERT.
- Session rollover during evaluation requires a new decision.
- Missing/legacy/crossed/nonfinite/boolean/naive/wrong-symbol/changed-policy/extra-TTL
  or malformed persisted quote metadata fails closed.
- Signal expiry/future/naive timestamp and unsupported live timeframe cannot be
  bypassed by a fresh quote. Quote expiry boundary and clock rollback covered.
- Pending re-decision with new quote restores legitimate eligibility; denial/outbox
  failure rolls back and leaves the connection usable.
- Duplicate admission, original quote expiry, changed-level/blocked re-recording and
  closed-trade repeats preserve original decision lineage and outbox counts.
- Eight concurrent attempts produce one trade and one admission audit decision.
- Original audited decision plus final close remains intact after repeat attempts.
- NumPy boolean numeric fields and submicrosecond quote precision rejected.
- Offline compatibility and actual scanner live_tick argument verified.

The complete source and packaged suites also retain prior process-admission,
forced-kill/WAL, tracker outbox, GUI mock and recovery tests. Python/JavaScript syntax
and ZIP/member/SHA verification are recorded in the validation report. Tests are not
physical power-loss certification, Windows filesystem validation or broker fills.

## Remaining gates before enhancements

1. Run the intended Windows/MT5 account in shadow/demo mode through rollover, DST,
   spread spikes, reconnects and slow account/feed calls. Compare frozen signals,
   bid/ask replay and actual demo fills. No production-readiness/profitability claim.
2. Run long concurrent scanner/checker and lock-contention soaks on the real installation;
   monitor expiry denials, operational latency, audit throughput and WAL recovery.
3. Review historical approval lineage potentially overwritten before this update; do
   not auto-relabel missing evidence as delivered/admitted.
4. Validate broker session definitions and nominal candle cutoffs. The v2.5.21
   conservative calendar policy remains, not a broker/DST trading calendar.
5. Audit receipt retention/scaling, path relocation and partial-tail forensic handling
   still need coordinated designs; receipts are not automatically pruned or moved.
6. Saved research/export files are timestamped snapshots, not forever-live tickets.
   No atomic multi-file snapshot, broker transaction or coordinated-tamper defense added.
