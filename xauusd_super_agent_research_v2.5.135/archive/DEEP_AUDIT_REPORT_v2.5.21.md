# Deep pre-enhancement audit — v2.5.21

## Outcome and scope

Baseline v2.5.20. This pass addresses live data readiness, research-cache alignment,
publication timing and timestamp ambiguity. No new strategies, indicators or automatic
order execution. Findings below are reproduced locally; no actual Windows/Tk/MT5
broker session, demo execution or long-duration production soak was available.

## Confirmed defects and fixes

### 1. Fresh ticks did not establish candle freshness

Desktop and web loops accepted warmed frames based on row count. A fresh broker
quote could accompany old candle evidence; desktop also cached HTF frames separately.
Malformed data could reach pattern detection before downstream export/matrix checks.

A shared live gate now validates every supplied frame before scanning. Desktop also
requires every configured scan/HTF frame before building/persisting analytical packets.
Short/missing evidence stops admission/publication; existing quote-backed paper-trade
checks still occur first, so candle unavailability does not disable quote risk monitoring.
Web preserves its existing two-frame minimum for research but explicitly records
requested/missing timeframes and PARTIAL export coverage when applicable. Invalid
supplied frames stop the cycle rather than being presented as valid research.

Gate requirements: nonempty DataFrame, aware unique chronological index without NaT,
valid finite positive OHLC geometry, finite nonnegative volume, declared timeframe,
minimum temporal spacing, nominal completed latest candle, bounded nominal close age.
Historical gaps (weekends or missing bars) are not replaced with fabricated candles.

### 2. Health could report stale candle evidence as healthy

Reproduction on v2.5.20: fresh tick + two-day-old M5 candle + successful cycle yielded
healthy=True. Candle timestamps were stored but never evaluated.

Health snapshots now evaluate each recorded candle's nominal closure/age, include
per-timeframe diagnostics, reject ambiguous timestamps, and return a copy of timestamp
state. Cycle latency/error reset does not erase candle-age issues. Missing required
frames are checked by the scanner gate, not inferred from an empty health dictionary.

### 3. Timer-based research cache could disagree with current frames

Both loops refreshed historical FVG research roughly once per 60 cycles, independent
of bar arrival or corrections. Current exported frames could therefore be accompanied
by research from older/different data.

Cache reuse now requires equal source identity for the full frame set, OHLCV rows,
and timestamps. Reports carry per-frame identity hashes and last-bar-open cutoffs.
Old-bar corrections invalidate even when the latest cutoff is unchanged. New bars,
volume changes and timeframe removal also invalidate. Builder failures do not relabel
old evidence, and web exceptions clear the local report cache. Unchanged frames can
reuse a report with its original generation time. Hashes are diagnostic content-binding
identifiers, not authentication or proof of a trusted broker source.

### 4. A quote could age out during analysis or persistence

An initial freshness check does not bound time spent in analytical builders, account
reads, database work or audit flush. Desktop now checks freshness on entry and again
before export, decision persistence, paper admission, alert publication and UI update.
Web rechecks before export, database operations and dashboard replacement. Candle
cutoffs are rechecked against current UTC before export; web also rechecks before DB.
A failed gate invalidates current UI research and does not trigger an MT5 reconnect
for a data/code error. A paper trade admitted while the quote was fresh is not rolled
back if a subsequent flush takes too long; stale alert/cooldown publication is blocked.

### 5. Directional lifecycle silently guessed UTC for naive timestamps

Reproduction on baseline: an otherwise valid directional signal with naive signal_time
and naive as_of was accepted. Both values are now required to be aware. Legitimate
non-UTC offsets normalize to UTC. Offline tests now explicitly supply UTC rather than
relying on silent timezone assignment. This is an intentional stricter API contract.

## Policy and compatibility

Nominal close = open + interval. Maximum permitted age after nominal close:
M1/M5/M15/M30/H1/H4/W1: two intervals + 30 seconds; D1: three intervals + 30 seconds.
The daily allowance tolerates ordinary weekend gaps; it does not encode a trading
calendar. Minimum daily/weekly spacing allows a one-hour DST shortening, but closure
still uses the full nominal interval conservatively. A DST-shortened latest bar may
be blocked until its nominal close; long holidays/reopening can block intraday evidence
until a newly closed bar arrives. Validate this on the intended broker before changing
thresholds. This gate does not prove absence of all missing bars or correct broker
calendar labeling, and it cannot recover stale data.

Historical export/backtest/research interfaces are not subjected to today's clock.
Live launchers attach evaluated readiness to exports; files are timestamped snapshots,
not forever-live recommendations. If later work fails, an earlier export/analytical file
can remain on disk even while the current API/UI is invalidated. Check evaluated UTC,
bar cutoffs and freshness policy when consuming saved files. No multi-file atomic
snapshot protocol or broker-call atomic transaction has been introduced.

Both paper ledger and tracker remain schema 3. The v2.5.20 audit-path binding, pending
publication recovery, receipts and migration backups are unchanged. Stop old writers,
back up coordinated state/configuration and run one live launcher per directory.

## Validation

- 40 new regressions: stale/forming/future/NaT/naive/duplicate/reversed frames;
  OHLC/volume faults; wrong timeframe spacing; missing HTF; session gaps; daily
  allowance; cutoff aging; source correction/cache coherence; lifecycle offsets;
  stale-health reproduction; actual scanner-loop boundaries with mocked MT5 inputs.
- Late quote tests before export/DB, after account observation, and during flush.
  They verify no inappropriate UI publication/admission/alert/cooldown reservation.
- Complete 537-test source and packaged suites, Python AST/compilation,
  standalone/inline JavaScript syntax, archive CRC/member/SHA checks.
- Existing audit/tracker forced-exit/process-contention regressions retained.
- No production automatic order-execution markers introduced.

## Remaining gates before enhancements

1. Windows/Tk/MT5 shadow run: nominal daily/weekly closure, DST, holiday/reopening,
   stale bars with fresh ticks, reconnects, slow/blocked feed calls and account switches.
2. Measure per-cycle cost: full source hashing and validation can increase latency;
   a cycle exceeding quote freshness intentionally fails closed rather than using old data.
3. Long concurrent scanner/checker soak; NTFS/antivirus replacement contention and
   coordinated shutdown/WAL recovery on the intended installation.
4. Audit receipts remain unbounded; benchmark and design coordinated retention,
   absolute-path relocation and partial-tail forensic repair before deployment at scale.
5. Broker frozen-signal/bid-ask replay/demo-fill comparison. Theoretical OHLC FVG
   research still omits empirical spread, slippage, commission and fill assumptions.
6. No claim of zero bugs, profitability, physical power-loss certification, guaranteed
   broker atomicity, coordinated-tamper resistance or production readiness.
