# Deep pre-enhancement audit — v2.5.19

## Scope

Baseline v2.5.18. This pass targets a remaining legacy FVG research engine and the
tracker's treatment of incomplete frames/clock changes. It also fault-injects the
known tracker publication boundary to distinguish corrected bugs from open risks.
26 new tests bring the suite to 466. Linux/synthetic/mock tests only: no real Windows
Tk/MT5 broker session, demo fills, sustained soak, profitability or certification.

## Reproduced and corrected issues

### 1. Invalid configuration/data could become usable research evidence

The research engine lacked positive-integer checks on horizon/min_samples. Empty
mapping shortcuts accepted invalid sample thresholds. Malformed/short input could
bypass checks or fail with incidental KeyError; NaN/negative volume and invalid
prices/indices had no consistent barrier.

Configuration is validated before missing-data shortcuts. Supported timeframe names,
unique aware chronological finite timestamps, complete unique OHLC/Volume columns,
positive finite prices, valid candle geometry and nonnegative volume are required.
Boolean prices/volume are rejected. Derived plan geometry is validated too: finite
positive candles do not by themselves guarantee a positive stop after ATR adjustment.
None frames remain explicit INSUFFICIENT_DATA, never fabricated readiness. Source
frames are copied/normalized for calculation, not mutated. Pandas compatibility uses
Series.map/apply rather than requiring the newer DataFrame.map API.

### 2. Censored setups diluted reported expectancy

NO_TOUCH and EXPIRED rows carried r=0 and entered the expectancy denominator. Unknown
returns were therefore presented as known zeros, mixing formation count with resolved
trade-return evidence.

These rows now carry r=null. Expectancy uses only resolved WIN/LOSS rows and is
explicitly conditional on resolution. Untouched/expired counts and a touched-setup
resolution rate are reported. This is not an unbiased unconditional expectancy:
censoring may depend on the path, and excluding unresolved trades can create selection
bias. Do not infer profitability, a calibrated probability or portfolio P&L from it.
Reported drawdown is explicitly the resolved FVG result sequence, not an account equity
curve; overlapping setups are not a capital allocation/exposure simulation.

### 3. A last fully observable formation was omitted

range(22, len(df)-horizon-1) excluded the final index whose horizon ends at the final
available bar. The upper bound is corrected to len(df)-horizon. Formation-to-horizon
is now disclosed as bars measured from the formation bar, not from eventual entry.
Late touches have less remaining time by model design; this release does not change
that into a new holding strategy.

### 4. Entry-bar extremes could precede the simulated entry

A midpoint touch plus target extreme within one OHLC bar does not prove that the
target occurred after the touch. The old loop checked the entire touch bar and could
claim a WIN based on a high/low that occurred before entry.

For target-only touch bars, the model accepts a same-bar target only when its assumed
entry is available at the bar open (BUY open <= entry; SELL open >= entry). Otherwise
it flags entry_bar_target_ambiguous, does not claim that target, and can resolve on
later bars within the same formation horizon. If no subsequent resolution occurs,
the setup remains EXPIRED with unknown return. Tests cover BUY/SELL symmetry and
later-bar resolution. When stop and target both occur, STOP_FIRST remains the
conservative ambiguity assumption rather than claiming a reconstructed price path.

This is still a theoretical midpoint-touch model, not an authenticated limit-order
fill simulator. Spread/commission/slippage, gaps/limit-or-better fills, order timing,
broker stop constraints and execution history are not modeled. Source OHLC alone
cannot establish exact intrabar fills. Win/Loss r is an assumed -1R/2R, not cash P&L.

### 5. Display timezone changed session labels; prices were rounded in evidence

Research classified formation sessions using the index's displayed hour, so the
same instant labeled differently in UTC versus Asia/Karachi. Calculation index and
formation output now normalize to UTC. Trade entry/stop/target prices preserve their
source calculation precision instead of cent rounding. Derived invalid levels fail
closed. Other analytical modules still contain presentation rounding and separate
session definitions; no claim of global unification is made here.

### 6. Missing timeframes falsely expired zones

The tracker incremented missing_cycles for every stored zone not in current_ids,
even when its timeframe was absent from the incoming packet. Partial feed availability
or switching to fewer scan timeframes could therefore mark valid zones EXPIRED.

An omitted timeframe now freezes its absence countdown. Only a supplied timeframe
with valid analysis and no matching zone counts as observed absence. Retained historical
state is not declared current evidence: output exposes observed_timeframes,
unobserved_timeframes, and current_observed_active_count. The existing active_count
still counts retained unexpired zones; downstream readers should use the coverage
metadata before presenting them as currently observed.

Malformed packets still reject before persistence. A present empty FVG list means
explicit observed absence, whereas a missing timeframe means unknown. The legacy
expiry test fixture now supplies an empty H1 analysis instead of pretending no H1
data means a confirmed absence. Coverage-only changes do not invent lifecycle events.

### 7. Tracker clock rollback/future formations were accepted

A prior evaluation timestamp could replace newer generation/last-seen timestamps.
Future formations could enter the tracker. Both are now rejected before state writes.
Clock rejection is fail-closed; a real machine clock correction may require operator
review/wait for verified timing rather than resetting the state. Aware UTC comparison
is used, not stripping offsets. Source feed/session timestamp correctness still needs
validation on the intended broker.

## Fault injection: unresolved tracker publication gap

A focused failure was injected into the second JSON write:

- First write committed one NEW_ZONE transition into tracker state/history.
- Event-file mirroring raised OSError immediately afterward.
- Repeating the same packet produced zero newly emitted transitions because the
  zone was already committed.

Observed diagnostic: COMMITTED_TRANSITIONS=1, RETRY_EMITTED_TRANSITIONS=0.
Thus state-to-event/audit publication is not atomic and event history is not evidence
of successful audit delivery. A paper-audit append failure after tracker success has
a similar gap. This release DOES NOT fix or certify that recovery path; it must not
be described as complete crash recovery. History can assist forensic reconciliation,
but bounded retention (500 events) can eventually remove undelivered evidence.

A durable tracker-event outbox with stable delivery IDs, idempotent append, persisted
acknowledgments and reconciliation is a separate required change. It must be tested
at every commit/append/ack crash boundary before strategy enhancements. The existing
paper-ledger outbox protects its own decisions/outcomes, not these research transitions.
Do not silently truncate logs or delete history to make startup pass.

## Validation

- 466/466 complete tests; 26 new regressions.
- Malformed configuration/data, missing-data readiness, symmetric entry ordering,
  censored accounting, complete-horizon tail, price geometry/precision, UTC labels,
  source-frame immutability, partial coverage, evaluation/future timestamp boundaries.
- Existing real analytical-builder/export pipeline, GUI and mocked whole-loop tests
  remain in the full suite.
- Source/package tests, Python parse/compile, Node syntax, execution-marker scan,
  ZIP CRC/exact members and all payload checksums recorded separately.
- Separate fault-injection diagnostic documents the open publication gap; its
  observed failure is not counted as a fixed regression or crash-recovery success.

## Upgrade and remaining gates

Ledger remains schema 3; tracker remains schema 2, with no new migration. Stop old
writers and preserve coordinated data/logs/config backups. Run one standard live
launcher per installation. Valid v2.5.18 state remains compatible, but previously
future-dated/invalid records may require verified forensic review. Do not delete the
ledger, audit log or daily-risk anchor to bypass validation.

Research semantics change: NO_TOUCH/EXPIRED r is now null, expectancy is conditional,
entry-bar target classification can change, tail formations increase coverage, and
session labels are UTC. Update consumers that sum all r values and invalidate old
comparison assumptions; old and new report results are not interchangeable. This
model change fixes accounting/order ambiguity, not trading performance.

Before enhancements:
1. Implement/test tracker-event durable publication and reconciliation, including
   forced interruption, corrupted tails, lost receipts and history retention.
2. Complete intended Windows/MT5 sustained smoke/shadow validation: clock/reconnect,
   account switches, partial frames, file contention and empty/error/success cycles.
3. Compare frozen signals, full bid/ask replay and actual demo fills; OHLC touch
   research is not execution evidence and manual outcomes are not automatically verified.
4. Audit remaining analytical persistence health/cache cutoff coherence, session
   duplication, rounding, performance/retention, and recent-versus-baseline drift.
5. Keep web research data account-isolated; session pinning is not persistent
   ownership of its legacy DB. Preserve paper audit/anchor recovery safeguards.

Recommendation: v2.5.19 is a maintenance candidate with explicit open risks. Keep
strategy expansion paused; passing local tests do not establish zero bugs or broker
readiness, and the confirmed tracker publication gap is still an enhancement gate.
