# Deep pre-enhancement audit — v2.5.16

## Scope and evidence

Baseline: v2.5.15. This pass followed broker quote/account observations through
paper checking, SQLite persistence, account-owned daily risk, exports, and the
read-only web scanner. It adds 41 regression tests; the complete suite is 378.
This is a local Linux source/regression audit with mocked MT5 integrations,
not a broker-connected trial, an independent security certification, or a claim
that no bugs remain. No strategies or automatic order execution were added.

Baseline reproductions included older quotes changing tracked prices or closing
trades, loss of broker milliseconds, foreign-symbol observations affecting trades,
and accepting conflicting/boolean quote values. Newly required APIs were also
absent on the baseline; missing-API test errors are not counted as separate bugs.

## Findings and fixes

### 1. Quote ordering was not a durable state-transition boundary — high

Tracking could process an older quote after a newer one. This could change the
current mark or resolve a trade using data already superseded. Repeated quotes
also had no persisted identity across restart. Broker milliseconds were discarded,
so distinct observations could collapse to the same second.

The MT5 adapter now preserves milliseconds and verifies their agreement with the
seconds field. Invalid timestamps, boolean prices, crossed/nonfinite quotes, and
an explicitly disconnected terminal are rejected. Midpoint arithmetic avoids
summing two potentially very large prices.

Schema 3 stores a per-trade UTC timestamp and executable-side price watermark.
Checks and closes use BEGIN IMMEDIATE to read the watermark and perform the state
transition, peak updates, and close-outbox enqueue in one transaction. Older
observations and identical timestamp/price repeats are no-ops. Equal timestamps
with different executable prices are rejected. Once a timestamped observation
exists, an untimestamped direct mutation cannot override it. Queue failure rolls
back both trade changes and watermark. Tests cover separate ledger connections,
reopening, stale closes, and failed publication intent.

Submicrosecond pandas timestamps are explicitly rejected: storage uses Python
microsecond resolution, so silent truncation would create conflicting identities.
The legacy direct-ledger API can still operate without a timestamp before the
first watermark; production callers must supply validated observations. The
checker supplies timestamps and freshness checks, but ledger persistence alone
is not a fresh-data validator. Ignoring late ticks does not reconstruct the full
historical price path or prove which threshold was touched first.

### 2. Quotes could cross symbol boundaries — high

A checker call did not establish that its quote belonged to each selected open
trade. Explicit quote symbols now select only matching trades. A symbol-free
quote is accepted only when open trades span at most one symbol; ambiguous
multi-symbol calls fail before mutation. The feed includes its resolved symbol.
Native and NumPy boolean prices are rejected before arithmetic.

### 3. Account and daily-risk state had no durable owner — high

A terminal account switch or reuse of files could combine a different account's
quotes, equity anchor, and paper history. Runtime identity is now a SHA-256 scope
label over provider, positive login, server, company, and normalized currency.
Raw login is not added to portable exports or returned account payloads; existing
startup console output can still contain login. The digest is not authentication
or guaranteed anonymization.

The paper ledger binds once to the account digest and exact broker symbol.
Subsequent mismatches fail, including from a new process. Signals in a bound
ledger must carry matching runtime_profile context; admission verifies persisted
context again. Existing pending unscoped decisions require a new decision.

The daily-risk JSON anchor acquires account ownership under existing thread and
process locks. Legacy adoption preserves its day/equity anchor instead of resetting
loss history. A foreign owner, corrupt anchor, or missing anchor for an existing
profile blocks operation. Initialization is permitted only for a newly bound empty
profile, not a previously used profile. Boolean equity anchors are invalid.

Account observations bracket quote/frame collection and are refreshed before
export and admission. Scanner errors clear cached higher-timeframe research.
These checks narrow accidental account mixing; they do not prove the account was
unchanged at every instant. An A-to-B-to-A switch between observations or a switch
inside a single broker call can escape bracket checks. Separate terminal/profile
directories and operational discipline remain necessary.

### 4. Post-horizon prices could be reported as target wins — high

Target/stop resolution previously could precede expiry handling, allowing a price
observed after the forward horizon to claim an in-horizon outcome. Resolution now
uses quote observation time relative to opening. Quotes at or after the configured
horizon close as EXPIRED with a clearly labeled observed mark, not a horizon fill.
A valid pre-horizon target processed later can still resolve WIN.

An expiry mark is censored evidence. Positive EXPIRED marks no longer offset
weekly losses; negative marks are retained conservatively. The weekly gate is
therefore a risk estimate, not a realized financial P&L statement. Without valid
quotes, checking pauses rather than inventing an exit price. Sampled paper fills
are still not tick-complete execution evidence or demo fills.

### 5. Web readiness could survive invalid account/feed observations — high

The START.bat read-only web path now pins account digest and symbol for its process
session, checks account before/after quote and frame retrieval, and applies a
30-second quote-age limit with a one-second future tolerance. Identity loss,
connection failure, insufficient frames, or exceptions invalidate live readiness,
signals, opportunities, events, and chart/research packets. Chart publication moves
to the final validated phase. Historical displayed account/price values may remain
but are explicitly disconnected, not new live observations.

Web pinning is in-memory only: its legacy research database is not persistently
account-bound across restarts. Do not share that research directory across accounts.
Separate API packets, exported files, and DB rows are not one atomic snapshot.
Tests execute the scanner/web control-flow harness with fake feeds; they do not
exercise a real terminal, browser, Flask deployment, or Windows process locking.

### 6. Portable provenance and deployment controls were incomplete — medium

Exports now accept a validated account fingerprint alongside broker/server/symbol
metadata. Paper CLI exposes audit/risk-state paths and deliberate legacy adoption,
plus fail-closed calendar and coverage controls. Read-only account collection
accepts finite zero/negative equity; paper sizing and profile/risk setup still
require positive equity. A zero-equity paper session can therefore pause tracking;
this is not a complete real-account exposure-management service.

## Upgrade and recovery — required before running

1. Stop all scanner/checker/web writers. Back up ledger (using a consistent SQLite
   backup or coordinated shutdown/WAL handling), complete audit log, daily-risk
   JSON, configuration, and exports as a coordinated set.
2. Confirm the intended terminal login, broker/server, account currency, exact
   symbol, and absolute data paths. Do not reuse one profile directory across
   accounts. Review legacy history and anchors; automatic attribution cannot
   establish where they originated.
3. Opening a schema-2 paper ledger migrates to schema 3 with a pre-migration backup.
   Schema-2 builds cannot read schema 3; never downgrade the live file in place.
4. Existing unbound history and anchors fail closed by default. Only after verifying
   their ownership, run one deliberate adoption, for example:

```bash
python scanner.py --symbol XAUUSD --ledger data/super_agent.db --audit-log data/audit_events.jsonl --risk-state data/risk_state.json --adopt-legacy-profile
```

Replace XAUUSD with the exact broker-resolved symbol and paths with your verified
profile paths. Then remove --adopt-legacy-profile for normal starts. This flag does
not override an already bound mismatch. Historical pending signals need redecision.
5. A missing owned anchor needs verified recovery/reconstruction, not deletion of
   ledger/profile to reset the loss limit. SQLite profile binding and risk-file
   binding are not a joint transaction: an interrupted first bind can require
   operator recovery. The build deliberately does not auto-reset that state.
6. Preserve acknowledged audit history. A partial/malformed JSONL tail continues
   to fail closed and needs forensic recovery; no automatic truncation is provided.
   Historical pre-outbox events are not silently backfilled.

## Validation

- 378/378 unit/regression tests; 41 new in this release.
- New tests cover millisecond precision, duplicate/conflicting/stale observations,
  symbol ambiguity, ledger restart and rollback, profile mismatch/adoption,
  schema-2 backup migration, risk ownership, actual-loop account-switch mocks,
  export provenance, CLI flags, and quote-time horizon/freshness boundaries.
- Existing independent-process/crash/outbox tests remain in the complete suite.
- Python parse/compile, JavaScript syntax, execution-capability scan, ZIP CRC,
  payload checksums, and packaged-suite rerun are recorded separately.

## Remaining gates before enhancements

- Run the intended Windows/MT5 broker demo/shadow environment: reconnect/account
  switch, rollover/DST, stale/millisecond quotes, spread spikes, symbol suffixes,
  and expiry boundaries. Compare frozen signals, full bid/ask replay, and demo fills.
- Test coordinated state recovery, forced shutdown, partial audit-tail forensics,
  owned-anchor loss, and long scanner/checker concurrency on that platform.
- Bind legacy web research storage persistently to profile or isolate directories.
  Define a coordinated snapshot/cutoff protocol for files, frames, and DB output.
- Quantify performance/retention for large histories; reconcile delayed observations
  using recorded replay rather than treating sampled paper outcomes as fill truth.
- Manual outcome CSVs are not automatically authenticated broker execution evidence.
  News/signal timing can still change between decision steps; broker/account bracket
  checks are not an atomic market-data transaction.

Recommendation: use v2.5.16 as a maintenance candidate, keep enhancements paused,
and complete broker-connected operational validation rather than infer production
readiness from another successful local regression pass.
