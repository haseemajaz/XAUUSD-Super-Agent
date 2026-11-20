# Deep audit — v2.5.56

## Scope and baseline
Maintenance baseline: v2.5.55. This pass audits public legacy Backtester history,
detector/candidate ownership, stored replay timestamps and standalone history
loading/publication. EventBacktester, live admission and strategy math were not
redesigned. It is an internal replay-integrity audit, not a profitability study.

## Reproduction
The legacy run path could silently accept malformed future candles when there
were no signals, bypass validation for short/empty data, use ambiguous timestamps
or mislabeled cadence and accept invalid candidate values. It skipped detector
exceptions, permitting apparently successful partial results. Per-trade timestamps
were formatted without timezone or sub-minute precision. Caller data was not
owned; mutations could change forward outcomes during a scan. Reusing one engine
continued its ID counter across identical runs. Full-history attrs could leak
through the historical prefix. Native history requests relied on a default rather
than explicit closure/cutoff evidence and lacked per-timeframe coverage metadata.

60 focused methods against unchanged v2.5.55: 47 failures, 9 errors and 4 passes,
no skips. These are regression outcomes, not independent defect counts. Baseline
errors include malformed detector output/direction, absent timing/coverage fields
and unsupported cutoff argument. Callback observations are asserted outside the
callback so the old swallowed-exception path cannot mask assertion failures.
All 60 methods pass on the revised implementation.

## Implemented contracts
1. Whole-frame validation precedes replay and short-history return. Requires
   canonical OHLC (unambiguous case/whitespace aliases accepted), aware non-NaT
   unique chronological index, microsecond-or-coarser timestamps, valid positive
   OHLC geometry and finite scalar values. Off-cadence/fractional or too-close
   intervals reject; whole-slot gaps are allowed and reported using the existing
   DataQuality rules. No reordering, interpolation or gap repair is performed.
2. Numeric text normalizes explicitly; booleans, temporal/complex/nonscalar data
   reject. Auxiliary Volume/Spread also validate finite/nonnegative. Missing
   Volume fills zero for compatibility, not measured activity. Only canonical
   OHLC/Volume/optional Spread are kept; arbitrary precomputed columns are not.
3. UTC normalization and detached scalar storage own the replay after copying.
   Every detector receives a separate prefix with attrs cleared: no future-tail
   coverage/cutoff metadata is supplied to it. This is not an atomic snapshot of
   arbitrary concurrently-mutating caller memory while the copy is being built.
4. Detector exceptions abort with context/cause, not continue as a partial run.
   BacktestCancelled propagates unchanged. List/tuple output and normalized
   candidate copies prevent malformed/mutable detector fields entering trades.
   Confidence/name/direction are checked; neutral contexts stay WATCH. Directional
   rows additionally require supported pattern type, matching timeframe, an aware
   timestamp equal to the current source candle open, positive directional
   geometry and finite derived R:R. Low-confidence malformed directional rows
   can now abort; this deliberately exposes detector data errors rather than
   silently concealing them below a threshold.
5. Results stage locally and update engine.trades only after successful completion
   and final cancellation check. Invalid/failed/cancelled runs expose no partial
   successful list. Run-local IDs reset for repeatability; persistent ledgers and
   broker IDs are unaffected. Direct external references already returned by an
   earlier successful run are not erased when another run fails.
6. Source-open timestamp is ISO UTC with original microsecond precision. New
   decision_time_utc =source open +nominal timeframe and entry_bar_open_utc is
   the actual next replay bar open (possibly after a gap). New fields are optional
   for old records; when present they must be paired, aware and consistent with
   nominal decision/entry order. This is not a fill timestamp or entry-price proof.
7. Optional as_of rejects nominally forming/future history. Direct offline calls
   without it remain wall-clock independent and cannot attest candle finality.
   Standalone jobs request closed_only=True and capture a cutoff before each
   native load. Loaded frames validate before regime/replay, including malformed
   short histories. Diagnostics record row coverage, first/last opens, nominal
   close, cutoff, gap counts and REPLAYED/INSUFFICIENT_DATA/UNAVAILABLE status.
   Missing timeframes can still be skipped, but their absence is explicit.
   Invalid data/errors preserve the prior result artifact rather than overwriting
   it; no automatic deletion, migration or repair is performed.

## Verification
1,763 tests passed on source, clean staging and exact extracted release, no skips.
60 new methods, 1,703 existing methods retained. Python AST/compile: 161 files.
JavaScript syntax: 2 standalone and 5 inline bundles; UI code unchanged this pass.
Manifest: 389 payload entries; ZIP CRC, exact membership and all SHA-256 verified.
No packaged runtime databases, Python bytecode/caches or logs. No direct order_send
call sites found. Tests use synthetic candles and mocked feed/SDK/regime adapters;
there is no Windows/Tk/MT5 broker test claim.

Fixture changes were limited to complete valid OHLC, aware M5 spacing and current
signal timestamps for existing recurring-setup tests. Assertions were not removed,
relaxed or skipped. Runner mocks remain synthetic, not broker execution evidence.
Web/paper/tracker schemas 4/3/3; OHLC manifest 1; Monte Carlo schema 1 unchanged.

## Remaining limitations and enhancement gates
Fixed UTC durations/cadence are not broker session calendars. D1/W1 DST-shortened
or nonstandard sessions can fail conservatively. A read that crosses a new bar
closure after its pre-load cutoff may be rejected even if closed by return; retry
with a fresh cutoff rather than weakening the gate. Historical staleness is not
blocked; old valid histories are legitimate research inputs. No full market-data
hash/signature, broker finality or fill provenance was added to these diagnostics.

Private _simulate still assumes validated internal inputs; it was not made a
standalone public raw-data API. Direct private calls bypass the new public
boundary. Whole-frame validation is linear, but repeated detector prefix copying
and scans remain expensive; this pass adds no history work cap or interrupt inside
normalization/native calls. Cancellation remains cooperative.

The legacy model still enters at the signal's supplied price without proving
reachability/fill, resolves same-bar ambiguity stop-first, excludes fees/spread/
slippage from gross R and measures holding horizons in bars despite gaps. Partial
same-frame horizons, tick replay, external broker calendars and empirical fills
need separate evidence. Session/killzone helpers still derive their historical
clock from the source bar-open stamp; harmonization with explicit decision-close
semantics remains a separate characterization audit. These fixes do not establish
strategy performance, calibration or realistic execution.

The disabled legacy shared-MT5 worker was not enabled or comprehensively refactored.
Unrelated detector internals may catch their own exceptions; this boundary detects
errors they surface, not errors hidden inside a detector. Copying/shape/hash checks
cannot establish authenticity of malicious but self-consistent numeric evidence.

Before enhancements: native Windows/Tk/Python3.12/MT5 startup/reconnect validation,
broker calendar/DST and closed-bar cutoff checks, frozen OHLC versus bid/ask tick
and demo-fill comparisons, stale/feed/spread cases, sustained scanner/checker
contention and coordinated shutdown/recovery remain required. Use a fresh extraction
and back up operational data. Existing artifacts/data are not automatically repaired.
