# Deep maintenance audit — v2.5.31

## Scope and baseline
This pass checks external gold-context and news-calendar parsing, timestamp/type integrity, historical
macro evaluation and optional-input handling in both scan entrypoints. It is not a market-data study,
provider certification or strategy-performance claim. Verified v2.5.30 ZIP SHA-256:
`203014b1e747f0fae2ec150dc6026129f80cee2595844fa26f1ea4be5ee077c8`.
ZIP CRC/all 277 payload hashes passed; unchanged baseline suite passed 899 tests (15.506s).

## Reproductions / traced issues
1. A CSV with duplicate dxy_change_pct headers returned the last value silently. The same reproduction
   used a naive timestamp, which was implicitly localized as UTC rather than verifying timezone context.
   Invalid timestamp rows could be skipped, leaving an older observation selected without warning.
2. Direct GoldContext numeric text passed finite/range checks but was not normalized. A value '1' with
   float correlation -.6 then raised TypeError in arithmetic. Boolean values also became numbers via
   float(); NaT/submicrosecond/naive context times did not have a strict canonical boundary.
3. Direct macro packet construction only range-checked context and did not enforce observation age or
   future cutoff. Loading through the CSV helper had some age gates, but direct calls could bypass them.
   Processing wall-clock time alone was not an explicit historical evaluation contract.
4. Optional macro load errors escaped and failed the whole scan cycle. The CLI passed a relative path
   to a loader that used the current working directory, unlike the web data_path caller. Launching from
   elsewhere could therefore load another installation's CSV or miss the intended source.
5. Pandas could convert boolean Close values to 1 and temporal Close values to positive epoch/duration
   numbers. The standalone technical validator then treated these as prices. Non-frame input could also
   fail with incidental TypeError before reaching its validation check.
6. An unterminated news-title quote was accepted by default csv.DictReader and marked source available.
7. Caller-supplied coverage_metadata without CSV checksum passed require_coverage when no sidecar existed.
   The exact-byte binding applied only to metadata loaded from a sidecar. Reproduction: an empty CSV
   plus unbound metadata returned blocked=False and source_available=True.
8. Boolean news windows became 1/0 minutes. Finite but unrepresentable windows could raise raw overflow.
   Adding/subtracting windows from minimum/maximum datetimes overflowed even though delta comparisons
   could classify the event safely. Missing-file source_available keyword could cause duplicate-argument
   TypeError rather than returning truthful unavailable state.

## Corrections
### Strict optional macro source
Gold CSV requires time_utc, unique headers and observation instants, exact declared column counts and
strict quoted-record parsing. Timestamp failures are reported, not skipped into stale fallback evidence.
Unsorted valid rows remain supported; latest non-future/non-stale selection is preserved. Numeric out-of-
range/unparseable nullable cells remain missing as in the existing v2.5.10 contract; there is no invented
replacement value. Missing files and header-only valid snapshots remain optional/unavailable.

UTC normalization accepts explicit aware values only, rejects missing/NaT, boolean/epoch values and
submicrosecond truncation, and preserves offsets through UTC conversion. Age/evaluation arguments are
checked even when a file is absent. Relative paths are anchored to PROJECT_ROOT. Duplicate instants
written in different offsets are still duplicates. This is a strict single-composite-observation format;
merge asynchronous source updates deliberately rather than relying on equal-time physical row order.

Direct context validation returns a normalized immutable dataclass with float numeric values and UTC
stamp, not merely a validation pass over the original arithmetic operands. Bool/NumPy bool are excluded;
source must be a string. Technical input rejects duplicate columns, non-frames, boolean Close and
DateTime/TimeDelta prices. Existing short valid-frame warmup behavior and numerical price checks remain.
Technical validation is not a substitute for closed-bar provenance/freshness supplied by feed guards.

### Point-in-time packet semantics
build_gold_intelligence accepts as_of and max_age_hours. Validated context beyond that evaluation time
or older than the configured window is excluded; macro score/context/availability contribution vanish,
while technical evidence remains available. context_status distinguishes AVAILABLE, UNAVAILABLE, INVALID,
STALE and FUTURE; evaluated_utc records the explicit logical evaluation time. generated_utc stays actual
processing time. Loader None combines missing/stale/future-only absence into UNAVAILABLE; direct supplied
stale/future contexts have their specific statuses. This is not authentication or complete metric coverage.

Context warnings are separate from market-risk warning counts, so a file error does not invent a macro
volatility/crowding risk state. data_quality remains percentage of available numeric inputs, not trust,
provider completeness, quality certification or probability calibration. Standalone historical callers
must supply the correct as_of and appropriate market frame cutoff. Existing correlation tests now do so.

### CLI and web optional failure boundary
Both actual call blocks catch expected OSError, ValueError and csv.Error from optional source loading,
exclude the context and publish a technical-only packet with INVALID status and a generic public warning.
Console diagnostics retain the actual error; public warning does not echo file paths or raw source text.
Unexpected RuntimeError/programming exceptions are not swallowed. The packet receives the same broker
quote time used for loading, eliminating a separate default wall-clock freshness interpretation.

This fallback is intentional optional-data behavior, not a mandatory news-calendar bypass. Macro source
errors no longer take otherwise valid technical scanning down; missing macro is not treated as verified
neutral evidence. A host requiring macro context must impose that release requirement explicitly; this
maintenance release does not invent a new strategy/mandatory-context policy.

### News calendar consistency and arithmetic
Strict CSV parsing rejects unterminated records. Both caller-supplied and sidecar coverage metadata must
match SHA-256 of the single read CSV byte snapshot. If both are supplied they must agree; the loader does
not choose between conflicting versions. Direct NewsGate construction from event objects still accepts
coverage without a CSV hash because there is no CSV there; this remains explicit caller-owned evidence.

Missing paths set source_available=False even if callers passed True. News numeric window/age booleans
are refused, supported numeric-text configuration remains normalized, and unrepresentable durations get
ValueError. Event membership and coverage use differences between datetimes, not extending datetime bounds;
earliest/latest UTC and inclusive window/offset cases are tested. Invalid label collection types give
validation errors. No impact-name/currency/provider truth/completeness certification is added.

Default permissive missing/stale news behavior remains unchanged. fail_closed_if_unavailable and/or
require_coverage still enforce strict policy when configured; known blocking events still block in
permissive stale sources. Malformed news parsing/metadata errors continue failing startup/cycle rather
than being silently treated as an empty safe calendar. Constructor/scan cleanup and live invalidation
from previous releases remain operative.

## Validation evidence
46 new methods cover macro timezone/schema/row/quote/duplicate/timestamp/fallback errors; latest valid
past selection with unordered/future rows; stale/future-only, nullable numeric sanitization, evaluation/
age argument validation, submicrosecond rejection and installed-project path isolation. They cover
normalized direct operands without mutation, bool/NaT/naive/future/stale contexts, explicit historical
clock and age boundary, technical fallback/diagnostics, invalid error contracts, boolean/temporal/duplicate/
non-frame/short frame handling, actual CLI/web call blocks on source read/parse failures and escape of
unexpected programming errors. Calendar tests check checksum-bound supplied metadata, sidecar conflict/
agreement, missing-file availability, typed windows, overflow-safe datetime boundaries, offsets/inclusive
windows, labels and unchanged permissive policy. Existing full-cycle scanner/Flask/Node/fork/lifecycle/
ledger/risk suites remain. CSV/files, dataframes and production library functions are real; native MT5/Tk
and complete scanner/broker interaction are not. Actual call-block fixtures are AST-extracted, not a
claim of native Windows startup. Source/stage/package and syntax/hash results are in validation docs.

DB schemas remain web/paper/tracker 4/3/3. Gold JSON adds diagnostic fields; consumers should tolerate
these new keys and use explicit evaluated time, not infer it from generated time. No history, risk anchors
or account/audit/ownership binding is reset. No new application dependency, strategy or automatic orders.

## Remaining enhancement gates
- Intended Windows/Python/Tk/MT5 broker shadow startup/reconnect/shutdown, native symbol/lot/margin/cost
  validation, stale feed, rollover/DST and demo fill comparison remain required.
- Calendar checksum is consistency, not authenticity/completeness or correct impact classification.
  Obtain maintained real coverage; required coverage is an operator policy, not silently made default.
- Macro observation timestamp is not each metric's publication/vintage time. Verify correlations, COT,
  yields/DXY/options source lags and revisions with frozen point-in-time provenance before strategy use.
- Provider snapshots should be published via temp/rename; separate CSV/metadata writes can transiently
  mismatch. A structurally valid truncated/partial unbound macro snapshot cannot prove completeness.
- Naive macro timestamps now need verified offsets/Z; do not infer them from the host clock. Duplicate
  observation instants require a deliberate merge rather than arbitrary parser precedence.
- Technical-only operation is permitted for optional macro errors; source health is context_status/
  warnings, not the market risk_state or root API freshness alone. Mandatory macro policy is not added.
- Technical direct frames still need correct closed-bar ordering/cutoff from their caller. Source
  availability/quality/confidence are not broker authentication, calibrated win probabilities or edge.
- Long broker/data-volume concurrency and forced-kill/SQLite WAL/tracker/audit recovery remain gates;
  no distributed transaction, native process-isolation or global SDK lifecycle guarantee is added.
Live MT5 backtesting remains disabled. No profitability, bug-free, production-ready or security proof.
Keep enhancements paused until real provider/broker operational checks pass.
