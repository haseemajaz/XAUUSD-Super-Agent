# Deep maintenance audit — v2.5.35

## Baseline and scope
This pass checks OHLC snapshot publication/verification, declared timeframe cadence, quality/type metadata
and MTF source-window alignment. Fixtures are synthetic, not broker market-performance evidence.

The computer workspace did not retain the previous working directory, so the exact delivered v2.5.34
archive was restored rather than rebuilding from an older source. SHA-256:
`16160eae8896ea254480d20c81c67baf3cc6457ad361e6bc3bba66795c4dcaa4`.
ZIP CRC, exact member set, path safety and all 294 payload hashes passed. Unchanged baseline: 1075 tests
passed in 19.763 seconds. Work used a separate v2.5.35 copy; user histories/bindings were not reset.

## Reproduced or traced defects
1. Five-minute rows labeled H1 passed assert_usable: missing_intervals=0, no quality failure. Rounding
   delta/expected could not detect shorter or nonintegral steps. Research then assigned the wrong
   bar-close duration to that declared source.
2. A valid snapshot manifest edited to schema_version=true and quality.rows=999 still loaded three rows.
   Boolean equality with integer 1 admitted the schema; quality metadata was ignored.
3. Snapshot verification read CSV bytes for SHA-256 and then reopened the path through pd.read_csv. A
   replacement in between could make consumed data different from the verified byte snapshot.
4. Writer overwrote TF.csv before publishing its manifest via direct write_text. A failed/interrupted
   second write could destroy the previously coherent CSV/manifest pair. Concurrent writers likewise
   had no single publication commit point.
5. Manifest JSON/type/digest/creation/quality checks were incomplete. Duplicate keys chose a last value;
   safe-basename checks were platform-specific and did not uniformly reject Windows-shaped escape paths.
6. Normalization could merge case/whitespace aliases and lacked NaT/submicrosecond guards. Numeric
   conversion could make booleans, temporal values or nonscalar cells look like usable price evidence.
7. Any sufficiently long Friday-to-Sunday/Monday gap was counted as a scheduled weekend closure, even
   multiweek missing history. This masked missing-data diagnostics.
8. MTF retained caller frame references and accepted unrelated base histories. Later mutations or a
   substituted dataset could diverge from the declared auxiliary/source context; empty/invalid auxiliary
   frames and unsupported/duplicate scan configurations were not validated at construction.

## Implemented corrections
### Shared exact-byte parsing
research_ohlc.py extracts the already-tested v2.5.34 CSV parser into a utility with no strategy/MT5 import.
research_backtest.load_ohlc remains an import/re-export, preserving existing callers and test patching.
Both CLI and snapshot loading use the same header/row/time/geometry/optional-volume-spread rules. All
v2.5.34 input/scoring/atomic-export regressions remain in the full suite.

load_snapshot reads a manifest snapshot, validates its schema and references, then reads the selected CSV
once. Those exact bytes supply both checksum verification and parsing. The returned data therefore
corresponds to the verified snapshot, even if the physical path changes after that read; this is not a
promise to return the newest concurrently published manifest at function return.

Schema must be genuine integer 1, timeframe must be supported/exactly match, creation time must be aware
and microsecond-or-coarser, digest must be lowercase SHA-256 shape. Duplicate/non-finite JSON is refused.
CSV filename must be a portable basename with no drive, path separators, dot-directory or NUL, and the
ordinary symlink/resolved-parent escape is refused. Controlled directory ownership remains required;
these prechecks are not a claim of native Windows reparse-point/race-proof filesystem sandboxing.

Parsed source quality is recomputed. Legacy required numeric diagnostics, semantic UTC start/end and
new optional counters must agree. Boolean/negative/ambiguous counts are not trusted. The timezone label
must be supported and nonempty; legacy weekday/gap diagnostics are replayed in its declared context
before comparison, while returned frame diagnostics are UTC. This is consistency, not authenticated
IANA/broker provenance. Loading
normalizes instants to UTC; legacy offset range strings compare by instant rather than raw text.

verify=False remains an explicit opt-out from checksum comparison only. Digest/schema/path/timestamp/
CSV/quality checks still run, and attrs.snapshot.checksum_verified records false. It must not be treated
as verified broker evidence. Checksum consistency itself is not authentication or complete-history proof.

### Safe snapshot publication
Writer validates the whole serialized snapshot before filesystem publication, normalizes export times
into UTC, and records the original source timezone label separately. CSV generations use
TF.<sha256>.csv. A valid existing identical generation is reused; corrupt existing content or an ordinary
symlink is refused instead of silently repaired.

A unique tempfile is flushed/fsynced and atomically renamed for the new generation. The shared durable
JSON helper then atomically replaces TF.manifest.json; that pointer replacement is the commit point.
A failed CSV write cannot change the previous manifest; a failed manifest write leaves its previous CSV
reference intact. Threaded competing publications may select either final head, but every published
manifest points at its own completed generation. No mixed mutable TF.csv/head pair is exposed by this
new publication protocol.

Unused generations are intentionally retained, including an orphan if manifest publication fails. No
automatic cleanup/retention policy is invented; callers must manage storage without removing active
references. No legacy file is deleted, and valid old schema-1 TF.csv/basename manifests remain readable.
Consumers that directly assumed TF.csv must switch to manifest.file or load_snapshot. Schema version
stays 1 because its existing filename field already supports a selected basename; fields are additive.

File fsync/atomic rename and failure injection were exercised on Linux. Directory fsync remains best
practice where supported. These tests are not a native Windows sharing/AV/network-disk/power-loss or
full multiprocess operational recovery certification. Unexpected persistence errors still surface.

### Cadence and quality semantics
normalize_ohlc requires a DataFrame, unique nonempty case-insensitive column identities and an aware
DatetimeIndex without NaT/submicrosecond values. Timestamp duplicates remain available diagnostically
for inspect_quality; assert_usable/snapshot/MTF consumers reject them. Valid sorting remains supported.

DataQuality adds invalid_price_types and off_cadence_intervals with default-zero compatibility fields.
Boolean, temporal and nonscalar price cells become invalid numeric evidence, not silently converted to
positive price numbers. The existing nonfinite counter also covers cells rejected from numeric evidence.
allow_missing and all quality counters require genuine nonnegative integers.

Adjacent unique UTC opening-time differences must be at least the declared duration and an integral
multiple of it. Shorter/nonintegral steps are off-cadence, regardless of missing-slot allowance. Whole
missing slots count with integer quotient rather than rounding. CLI, snapshot and MTF paths deliberately
retain their previous diagnostic-only treatment of whole gaps; no price bars are synthesized. Direct
assert_usable still enforces its explicit allow_missing allowance, default zero.

The Friday-to-Sunday/Monday scheduled-closure heuristic is now bounded to 24 hours through four days;
longer gaps are missing history instead of one weekend. This is still a heuristic, not an exchange
calendar, holiday guarantee or full market availability check.

These checks cannot infer aggregation correctness when, for example, a longer source period is also an
integer-multiple sparse sample of a shorter declared period. One row cannot establish cadence. Actual
broker timeframe/session anchoring and candle-finality provenance remain required. Fixed UTC durations
also do not automatically describe daily/weekly DST-shifted broker candles; such mismatches need explicit
source/close-time reconciliation, not arbitrary resampling or a blanket timezone exception.

### MTF source-window alignment
Construction validates/copies base and provided auxiliary frames once, including cadence, price evidence
and optional volume/spread values. Missing optional sources may remain None; a present empty/invalid source
is not silently treated as verified neutral evidence. Configurations require a base source and scanned
base timeframe, supported names and no duplicate/string-as-sequence declarations.

Market fields normalize to finite numeric values, times to UTC microseconds. Casting cannot erase bool,
complex, temporal or nonscalar history values into apparently matching prices. A callback history must
match a contiguous source window by normalized values/index. This permits train/test windows starting
inside the archive, not just full prefixes, and permits additional derived columns. Missing/substituted
rows or prices are rejected rather than spliced into another source's auxiliary context. Equivalent
nanosecond/microsecond storage units of actual microsecond instants do not create a false mismatch.

Caller-frame block mutation no longer changes copied normalized market evidence. This is not tamper-proof
object encapsulation: do not mutate engine.frames directly, and unverified extra metadata is not provider
authentication. Changing the verified source should construct a new engine, not inject unrelated histories.

Auxiliary archives are sliced from validated copies at each decision close instead of being fully
normalized/revalidated every time. Standalone closed_history validates its own source and aware cutoff.
Only opening+fixed duration<=decision time enters the slice. Existing news/router/filter policy remains;
new source validation is not a new strategy. A real EventBacktester callback/window smoke case and mocked
filter inspection confirm contract/window/close-cutoff behavior without claiming native broker execution.

## Validation and compatibility
42 new regression methods cover cadence/gap/weekend/type/column/time/quality-count rules; actual CLI cadence
refusal; manifest shape/hash/quality/range/path/symlink/legacy/offset behavior; single-byte consumption under
replacement; valid-hash malformed CSV rejection; strict verify opt-out; failed CSV/manifest publication,
retained/reused generations, corruption refusal and four-thread publication; and MTF configuration,
source copies/substitution, semantic datetime units, actual backtester windows and H1 close exclusion.
All existing research/calibration/scanner/server/process/ledger/risk regression suites remain.

1117 tests pass; Python AST/compile: 134 files; JavaScript: 2 standalone + 5 inline bundles. Full source,
clean staging and reconstructed-package results are in VALIDATION_REPORT_v2.5.35.txt. Native MT5/Tk/Windows
was unavailable. No claim of profitability, complete coverage or production certification is made.

Database schemas remain web/paper/tracker 4/3/3. OHLC manifest schema stays 1 with additive metadata and
content-addressed filenames. Histories/audit heads/risk anchors/ownership bindings are untouched. No new
strategy, application dependency or automatic execution. Stop all launchers, back up and preserve the
complete coordinated data set before replacing code. Reconcile invalid legacy evidence deliberately;
do not fabricate quality fields, truncate distinct instants or delete ledgers to obtain approval.

## Required work before enhancements
- Intended Windows/Python/Tk/MT5 startup/reconnect/stale feed/spreads/rollover/DST, demo-fill/lot/margin/cost
  reconciliation, concurrent operational soak and forced-kill SQLite WAL/backup/ownership recovery.
- Trusted source directories, deliberate generation retention/cleanup and large-file/memory throughput
  benchmarks; no unbounded-history performance or race-proof filesystem security certification here.
- Broker/exchange session-aware close schedules, daily/weekly DST, source aggregation/finality and full
  gaps/holiday coverage. Current cadence and weekend checks do not prove those properties.
- Calendar completeness/publication vintages, frozen calibration/out-of-sample data and statistical
  dependence/multiple-trial evidence. Audit-order R curves are still not realized account equity.
- Other snapshot/export/native ingestion paths remain separate contracts; they are not all certified
  by this bounded OHLC snapshot/MTF pass. No claim is made that all possible bugs are removed.
- Live MT5 SDK backtesting remains disabled for shared SDK ownership safety.
