# v2.5.21 — Live readiness and source-bound research cache

Baseline: v2.5.20. Maintenance only; no strategy or order-execution enhancement.

- Validate live candle frames before scanning: aware, unique, ordered timestamps;
  finite valid OHLC/volume; nominal completed latest bar; bounded candle age; and
  minimum timestamp spacing consistent with the declared timeframe.
- Fail closed on missing configured desktop scan/HTF frames. Web retains its existing
  two-warmed-frame minimum, rejects invalid supplied frames, and labels partial export
  coverage instead of claiming that every configured timeframe is available.
- Recheck quote age and candle cutoffs before export. Recheck quote age before paper
  signal persistence, admission, alerts, and desktop/web dashboard publication.
- Replace timer-only FVG research caching with a source identity covering all OHLCV
  rows and their index. New bars, corrected old prices/volumes and timeframe-set
  changes invalidate the cache. Reports include source hashes and bar-open cutoffs.
- Clear web research cache on a failed scanner cycle, matching desktop behavior.
- Health reports now evaluate recorded candle age/nominal closure rather than merely
  echoing candle timestamps. A successful latency observation cannot hide stale bars.
- Reject naive signal/evaluation timestamps in directional lifecycle decisions;
  normalize aware offsets to UTC without guessing a timezone.
- Repair old lifecycle test fixtures to use explicit UTC and the web fixture to use
  actual H1 spacing, so tests no longer encode the behaviors being removed.

Validation: 537/537 tests; 40 new. Full source/package suites, Python/JavaScript
syntax and archive/member checks performed. Details in the validation report.

No ledger/tracker schema migration: both remain version 3. Preserve prior coordinated
backups and absolute audit binding. Live closure uses nominal UTC intervals, not
broker session schedules; holiday/reopen/DST behavior needs Windows/MT5 shadow runs.
Historical research entry points do not gain a mandatory wall-clock freshness gate.
