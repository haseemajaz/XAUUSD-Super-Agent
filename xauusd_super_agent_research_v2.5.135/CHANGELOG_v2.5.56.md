# v2.5.56 — Legacy replay history and detector boundary maintenance

## Corrected
- Public Backtester.run validates the complete input before scanning or accepting
  an insufficient-history result. A malformed forward candle is rejected even
  when no detector emits a signal. Actual valid short histories still return [].
- Required OHLC columns, unambiguous aliases, aware finite/unique/chronological
  indices, microsecond-or-coarser precision, finite positive geometry and valid
  declared cadence are checked. Reverse history is rejected, not silently sorted.
  Whole-slot gaps remain allowed and diagnosed; they are not filled.
- Numeric text is explicitly normalized to floats. Boolean/temporal/complex or
  nonscalar values are rejected; volume/spread must be finite and nonnegative.
  Missing Volume uses the existing zero-volume research convention, not measured
  broker activity. Canonical OHLC/Volume/optional Spread are retained.
- Source history is detached and normalized to UTC. Detector prefixes are separate
  copies without full-history attrs/cutoff metadata; later caller mutation cannot
  change the replay future after the owned copy has been created.
- Detector failures raise a contextual error instead of skipping windows and
  returning partial results. Detector output must be a list/tuple. Successful
  trades are committed to engine.trades only after the final cancellation check;
  failed/cancelled runs do not expose a partial successful trade list.
- Candidate confidence, direction, name, type, timeframe, aware current-source
  timestamp and directional geometry are checked before dedup/simulation. Neutral
  contexts remain non-trading WATCH evidence. Candidate fields are copied into
  a normalized Pattern; old/future timestamps cannot be reissued as current.
- Trade timestamp now preserves the source candle's UTC open instant/precision.
  Optional decision_time_utc (nominal candle close) and entry_bar_open_utc record
  the replay boundary. New timing fields must agree and obey entry >=decision;
  legacy records with both fields absent/null remain supported, not auto-repaired.
- IDs reset per replay run, making repeated runs on one engine deterministic in
  ID allocation. These are local replay IDs, not persistent broker trade IDs.
- Optional aware as_of enforces a nominal closed-history cutoff without imposing
  current wall clock on offline replay. Standalone MT5-history jobs explicitly
  request closed_only=True, capture a cutoff before each load, validate before
  regime/replay and record REPLAYED/INSUFFICIENT_DATA/UNAVAILABLE coverage statuses.
  Invalid loaded history aborts without replacing the previous result artifact.

## Compatibility
Build identity 2.5.56; web/paper/tracker schemas 4/3/3; OHLC manifest 1;
Monte Carlo schema 1 unchanged. No orders, thresholds, new strategy, migrations
or historical repairs. Stop-first ambiguity, gross signal-price entry assumptions,
bar-count horizon and five-bar scan stride remain unchanged. The shared live-MT5
backtest run API remains disabled. Closed_only adapters must accept that keyword.

Existing synthetic fixtures were completed with OHLC, aware M5 cadence and
current-candle detector timestamps; no existing assertions removed/relaxed/skipped.
60 new focused regressions; 1,703 prior methods retained. See audit limitations
before deploying to Windows/MT5 or considering enhancements.
