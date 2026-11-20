# v2.5.57 — Session decision clocks and contained range maintenance

## Corrected
- Session/day profiles, killzone/pre-window status and urgency, directional-score
  timing factors and Asian fade eligibility use nominal completed-bar availability
  (last source open +declared timeframe), not the source opening time.
- Midnight/weekday/weekly-template transitions use the same UTC decision instant.
  H1/H4/D1/W1 durations are explicit, not inferred from row spacing or host clock.
- Shared clock rejects unknown timeframes and naive, NaT, duplicated, reversed or
  submicrosecond index evidence. It never trusts attrs to override decision time.
- Asian and London ranges select only bars opening >=start and closing <=end;
  whole bars crossing either boundary are omitted, not partially reconstructed.
  Exact closing boundary is included. Asian ranges cap at the evaluation moment;
  a just-opened 22:00 session contains no not-yet-available 22:00 bar.
- UTC aware range endpoints are required; reversed ranges fail and equal endpoints
  yield an empty range. Returned ranges are copies, not mutable source views.
- 09-12 UTC now has the accurate London Session (Outside Opening Window) label,
  rather than the 21-22 dead-zone description. Its existing neutral confidence 28
  is preserved; no new entry or liquidity weighting policy is introduced.
- Asian-fade eligibility retains exact 07:00 through 08:30 inclusive boundaries,
  evaluated at completion time. The accidental allowance after 08:30 within the
  same minute is removed by full-precision timestamp comparisons.

## Compatibility
Source Pattern.timestamp stays a bar-open identity, matching v2.5.56 replay
candidate ownership and timing metadata. Existing strategy windows, score weights,
ATR/entry/stop/target math, LOOKBACK and confidence limits remain unchanged.
Timing-dependent classifications/signals can change intentionally at boundaries;
compare frozen replays before accepting historical results as interchangeable.
Private _utc_session/_asian_session now require callers to supply declared tf.
The old _bar_time_utc bar-tag helper remains, but active session evaluators do not
use it. Direct detector callers must supply closed candles with aware indices.

Build identity 2.5.57; schemas web/paper/tracker 4/3/3, OHLC manifest 1, Monte Carlo
schema 1 unchanged. Shared live-MT5 backtest run API remains disabled. No orders,
new strategies, migrations or historical repair. Existing assertions were retained
without fixture relaxations. 48 focused regressions; 1,763 prior tests retained.

See the audit for broker calendars, DST policy differences and nominal-clock limits.
