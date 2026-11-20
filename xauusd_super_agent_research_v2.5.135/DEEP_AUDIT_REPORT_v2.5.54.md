# Deep audit — v2.5.54

## Scope and reproduced defects
Maintenance baseline: v2.5.53. This pass examined legacy backtest aggregation,
raw replay outputs, publication, the active saved/cached result HTTP endpoint and
its dashboard interpretation. It did not add strategies or validate profitability.

Reproductions demonstrated: inconsistent sign/status evidence being accepted;
unknown terminal records being silently omitted; non-finite records/aggregates;
small residuals lost to ordinary accumulation; overflow-prone profit-factor sums;
unsupported statistics presented as zero; sub-cent target R rounded to zero;
unvalidated cache/file payloads; duplicate/non-finite JSON accepted; and a
win-rate-only PROFITABLE badge despite negative historical R. Reports and UI
could therefore look successful without trustworthy internal evidence.

62 focused regression methods run against unchanged v2.5.53: 50 failures,
5 errors and 7 passes (no skips). Those are test outcomes, not independent bug
counts. Errors cover baseline numeric serialization and missing response fields.
The same 62 methods pass on the revised code.

## Resulting contracts
- Raw BacktestTrade numeric evidence is finite Real, not text or booleans; numpy
  scalar producer values normalize to native JSON numbers. Positive directional
  geometry, nonempty labels and supported timeframes are required. Trade IDs are
  unique within their timeframe. Terminal win/loss/expired only; no inferred BE.
- WIN/LOSS signs must agree. Finite expired marks remain censored. No resolved
  observations => null win rate/expectancy; absent category averages retain API
  zero placeholders but display as unknown. All-loss profit factor remains zero;
  no losses means undefined/null profit factor. Empty analyzer input stays {}.
- Finite aggregate helpers preserve cancellation residuals. Exact-operand decimal
  accumulation makes cumulative R O(n); any unrepresentable float prefix is
  refused, even when final cancellation could be finite. Display rounding does
  not overwrite replay target R, signed expiry marks or excursion peaks.
- Curves use input record order, not chronological realized account equity;
  retained curve length is min(resolved count, 200), tail min(all records, 100).
- Result reader checks counts, rate support, finite metrics, breakdown support,
  retained terminal records and duplicate identities. Legacy type groups without
  explicit win/loss counts use a feasible one-decimal rounding interval.
- When the tail contains every record (<=100), raw outcomes recompute root and
  group metrics and curve order/prefixes. Larger histories cannot be fully
  authenticated/recomputed from the truncated artifact; only available shape,
  support, finite fields and retained evidence are checked.
- API-success artifacts require aware generation/provenance timestamps, nonempty
  build/runtime labels, valid symbol/timeframes and matching configuration SHA.
  Historical build versions remain allowed; artifacts without sufficient metadata
  are unavailable, not auto-upgraded. Configuration hashes are self-consistency
  evidence, not signatures, broker identities or market-data provenance.
- Optional Monte Carlo blocks require finite, ordered percentiles, bounded
  probabilities, positive configuration/counts and finite sampled curves. This
  validates serialized shape, not the stochastic model or out-of-sample accuracy.
- Disk parsing rejects duplicate nested/root keys, NaN/Infinity, exponent
  overflow and malformed roots, with a 16 MiB opened-handle read bound and UTF-8
  BOM support. Invalid evidence => HTTP422; file access failure =>503; absent
  file =>200/unavailable. Corrupt explicit cache values never fall back to disk.
  Valid packets are detached and carry ready/source fields. Reads do not repair
  or mutate artifacts. Cancellation precedes validation and publication.
- UI keeps null statistics unknown, labels historical gross/input-order R and
  replaces win-rate profitability recommendations with reported R descriptions.
  Prior result displays are hidden after rejected reads; missing equity/MC clears
  prior charts. There is no new recommendation or trading policy.

## Verification
Full source, clean-stage and extracted-archive suites: 1,655 tests each, no skips.
Python: 157 files parsed/compiled. JavaScript: 2 standalone files and 5 embedded
bundles syntax-checked. Selected display functions additionally execute in Node
against stub DOM controls, including unknown/zero metrics, negative-R badge and
empty-equity clearing. These are not native browser rendering tests.
62 new regressions; 1,593 existing methods retained. Prior runner fixtures were
completed to satisfy publication integrity; existing assertions remain unchanged.
Manifest verifies 379 payload files, plus manifest itself; archive CRC, exact
membership and every payload SHA-256 verified. Validation report records runs.

## Limitations and next gates
These are internal-integrity checks, not proof of fills, trade geometry-to-P&L
identity, costs, calibration or profitability. Legacy exit_price=0 placeholders
remain accepted; timestamps on individual trades are nonempty labels, not feed
freshness attestations. Gross R is not fee/swap/commission-adjusted net P&L.
Generation timestamps are not staleness or future-time authentication. Finite
malicious values with recalculated hashes cannot be established as genuine.

Monte Carlo uses existing rounded summary inputs. Its distribution, trial policy,
curve-length alignment and the existing sampled-curve mean labelled Median need
an independent model/display audit; this release does not certify them. Large
history reconstruction and full external market-data lineage remain absent.

Before enhancements: compare frozen replays (including newly preserved tiny R)
against broker bid/ask ticks and demo fills; run native Windows/Tk/Python3.12/MT5
startup and reconnect tests, rollover/DST/spread/stale-data cases, sustained
scanner/checker contention and coordinated kill/recovery tests. No real broker
or Windows session was exercised here. Keep enhancements paused until those
integration gates are evidenced. Back up operational data before upgrading; no
historical result/ledger repair is automatic. No order execution was added.
