# Deep audit — v2.5.57

## Scope
Baseline: v2.5.56. Audited legacy session/day context, London/NY killzones,
pre-window/urgency flags, composite score's timing factors, Asian range fade
eligibility and Asian/London range slicing. Strategy expansion stayed paused.
The audit does not establish profitability, forecast calibration or broker fills.

## Reproduced defects
Completed-candle detectors evaluated the final candle's opening timestamp even
though its full OHLC became available only at nominal close. This shifted session
start/end, pre-window warnings, urgency, midnight weekday/template classification
and the timing bonuses inside the directional heuristic. H1/H4 and daily sources
could lag their declared availability by an entire timeframe.

Open-time-only range slicing could accept whole OHLC candles extending past the
session endpoint/evaluation moment. A newly opening Asian 22:00 candle could
be included before it completed. 09-12 UTC incorrectly fell through to the
21-22 Dead Zone label. Asian fade tested minute <=30 and could remain eligible
past 08:30.000000 within the same minute; it also used the earlier source clock.

48 focused regressions on unchanged v2.5.56: 37 failures, 1 error, 10 passes;
no skips. These are regression outcomes, not an independent defect count. The
baseline error reflects timezone-ambiguous range comparison. Tests adapt to the
old helper signature so range failures reflect old open-time semantics, not a
missing new tf keyword. All 48 methods pass after correction.

## Implemented contracts
A shared session_clock module validates an aware, finite, unique chronological
DatetimeIndex at microsecond-or-coarser precision and a supported explicit
TIMEFRAME_SECONDS duration. It computes each nominal close in UTC and derives
the latest availability instant without host clock, attrs overrides or spacing
inference. It does not independently attest input OHLC/cadence or broker closure;
caller/upstream data validation and completed-candle ownership remain required.

Four legacy clock consumers now use that availability instant: session/day and
weekly-template context, killzone/pre-window/urgency, directional-score timing
factors and Asian-fade window eligibility. Pattern.timestamp still identifies the
original bar open; it is not rewritten to pretend the signal belongs to another
bar. v2.5.56 candidate ownership and stored nominal decision/entry fields remain
consistent. Tests exercise the actual legacy replay path with the killzone
scanner at a first 07:00 decision and verify no new 09:00 killzone entry.

Legacy London/NY windows stay 07-09 and 12-14 UTC, half-open at their ends. Day
classification rolls at the decision midnight. Asian fade stays 07:00..08:30
inclusive at the exact final instant, but rejects later sub-minute instants.
The 09-12 continuation context receives a correct neutral label/description;
its previous 28 confidence remains. Existing score coefficients and all price
math/LOOKBACK/confidence ceilings are unchanged. Correcting the clock changes
which old coefficient applies and can change signals; this is not a new strategy.

Asian/London OHLC ranges require open >=session start and nominal close <=end.
Endpoints are aware UTC instants; reversed ranges reject, equal endpoints are
legitimately empty. A candle closing exactly at the end is allowed; crossing
candles are omitted rather than split. Asian night's end is capped at the supplied
evaluation moment and 07:00, with 22:00 selecting the new night. These rules cannot
infer intrabar session highs/lows from a cross-boundary whole-candle OHLC.
Selected ranges are copies; helpers preserve source data/indices. Private range
callers must now pass a declared tf; no interval guessing is performed.

## Verification
Full source, clean stage and exact extracted archive: 1,811 tests passed each,
no skips. 48 new methods plus all 1,763 previous methods. No existing assertion
removed, relaxed or skipped. Python AST/compile: 163 files. JavaScript syntax:
2 standalone +5 inline bundles (UI unchanged this pass). Payload manifest:
394 entries, exact ZIP membership/CRC and all SHA-256 verified. No packaged
runtime databases, Python caches/bytecode or logs. No direct order_send call sites
found and no automatic execution added. Native feed/broker/Windows not exercised.

## Limits and next gates
Nominal fixed-UTC durations are not broker session calendars, holidays or DST
finality. Daily/weekly availability can differ from a real broker's session end;
this must be shadow-tested, not fixed by silently localizing naive timestamps.
The helper is a completed-candle analysis clock, not current polling, quote or
order-admission time. Delayed polling, gaps/weekend reopen and coarse timeframes
may leave the nominal source context older than the live quote; live freshness,
calendar and risk gates must independently evaluate actual admission time.

Other modules use DST-aware London/New York local windows or separate session
labels (live filters, market context, portfolio controls). This pass does not
harmonize those policy definitions or choose a new production calendar. Legacy
fixed-UTC research labels can still disagree with those live policies; resolve
with a separately scoped policy/characterization audit before enhancements.

Fully-contained ranges can have too few candles on coarse timeframes; existing
minimum-sample behavior remains. Missing range data does not reconstruct missing
history. Detector-internal legacy exception handlers are not all refactored here.
Clock validation does not authenticate OHLC, actual prices or a malicious but
self-consistent dataset. Direct callers supplying forming bars violate the stated
contract; no standalone broker-finality attestation is inferred.

Historical results can change at corrected boundaries. Before enhancements run
frozen before/after replay comparisons, then native Windows/Tk/Python3.12/MT5
validation of calendar/DST, midnight/rollover, delayed/stale feeds, reconnects and
spread spikes. Compare gross signal-price OHLC outcomes with bid/ask tick replay
and demo fills. Legacy fill/reachability/cost assumptions, prospective calibration,
sustained scanner/checker contention and coordinated kill/recovery remain gates.
Use a fresh extraction and back up operational data; no historical artifacts,
ledger records, schema versions or thresholds are automatically rewritten.
