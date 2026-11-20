# Deep maintenance audit — v2.5.34

## Scope and verified baseline
This pass follows offline research CSVs through base/additional frame selection, single/MTF news wiring,
calibration scoring and JSON publication, plus shared timestamp precision parsing. Fixtures are synthetic;
this is not a strategy-performance study or native Windows/broker test.

Delivered v2.5.33 ZIP SHA-256:
`0a052cf775f1c7f873b94e3dfd84c2c600ed8c9bb150842d56ec87d09bb271ce`.
CRC and all 290 payload hashes passed. The unchanged baseline passed 1030 tests in 21.479 seconds.
An isolated v2.5.34 copy was used; no user histories, audit chains or ownership/risk bindings were reset.

## Reproduced/traced defects
1. A CSV with naive time plus duplicate Close headers loaded with UTC-assumed index and columns
   Open/High/Low/Close/Close.1. Pandas renamed the duplicate, masking ambiguity instead of rejecting it.
   Multiple time aliases likewise selected one by preference without disclosing conflicting time sources.
2. Research main with --news-calendar pointing to a nonexistent CSV, no --frame and valid OHLC wrote
   a successful result. Calendar loading/evaluation existed only inside the MTF branch; the single-frame
   detector path ignored the request entirely.
3. Base/additional timeframe identifiers were inconsistently normalized. Repeated declarations could
   overwrite the frame dictionary, including its base entry, while the separate base df still represented
   the original file. This could misalign frame diagnostics/source identity with actual simulation input.
4. Higher-timeframe data were only normalized/sliced, not uniformly structurally validated by the CLI
   before use. Short unused/malformed auxiliary frames could remain present in the research context.
5. A requested per-bar spread column could be missing and use constant cost instead. Standard/custom
   volume/spread validation and header identity were not enforced at import.
6. Source provenance only named the base CSV; it did not bind exact frame bytes, auxiliary sources,
   timestamp semantics or the silent sorting transformation.
7. calibration_metrics([valid .9 win, NaN losing forecast]) returned samples=1 and apparently favorable
   scores, silently omitting the malformed losing record. Boolean probability and bins=True were accepted
   as a perfectly scored one-bin forecast. Malformed outcomes/missing fields were also silently excluded.
8. Shared stored_stamp parsed comma/compact/fractional-minute nanosecond forms and truncated them:
   00:00:00,123456789Z, 000000.123456789+00:00 and 00:00.123456789Z all became .123456 microseconds.
   The earlier precision regex only recognized colon-separated seconds with a decimal dot. Distinct
   source instants could therefore collapse when read through semantic ledger identity.
9. Research JSON used direct write_text/default JSON NaN permissiveness, risking partial replacement
   or invalid non-finite artifacts. Other output paths already used the strict atomic helper.

## Corrections and exact contracts
### Single-snapshot OHLC import
The CLI loader reads bytes once, hashes those exact bytes and parses a UTF-8/BOM-aware strict CSV snapshot.
Headers are trimmed; case-insensitive collisions are refused, including standard/auxiliary fields. Exactly
one time/datetime/date alias and all four OHLC columns are required. Physical row widths must match headers;
malformed quotes/empty data are not silently skipped into another interpretation.

Bar timestamps require standard explicit-offset ISO form: four-digit date, T/space, HH:MM with optional
seconds/microsecond fraction, and Z or +/-HH:MM. Comma fractions require normal CSV quoting. Naive/epoch/NaT,
submicrosecond fractional runs and unsupported timezone/clock syntaxes are refused, not implicitly UTC
localized or truncated. Dates/offsets still must be valid under the shared aware timestamp parser.

Instants normalize to UTC before duplicate checks. Distinct valid unsorted rows retain previous sorting
support; rows_reordered discloses that transformation. The loader does not manufacture missing bars or
assert that every interval was present. Existing data_quality reports preserve gap/weekend diagnostics.
Explicit-offset bar opening semantics do not establish that the input was a finalized closed candle.

OHLC values normalize to floats and must be finite, positive, and satisfy high>=open/close/low and
low<=open/close/high. Standard optional Volume/Spread must be finite/nonnegative. If --spread-column is
specified, it must exist in the base input, normalize to a finite/nonnegative number and be bound to the
actual final column name. It cannot silently fall back to --spread. Without the flag, existing constant
cost configuration remains. Extra named columns are preserved, not treated as verified model features.

Every base/additional frame passes this same loader before analysis. This does not prove timeframe cadence,
market session alignment, source authenticity or point-in-time revision history; those remain separate
research/provider requirements. The loader materializes bytes/rows/frame in memory; benchmark very large
inputs. Structural strictness is not a completeness or operational throughput certification.

### Canonical frame map and lineage
Base/additional timeframe names normalize to supported uppercase identifiers. TF=path declarations are
validated together before file reads; duplicate base/auxiliary names and missing paths/unsupported names
are errors, never silent overwrite. Splitting once at '=' still permits that character inside file paths.
The actual base df comes from the canonical frame map, eliminating a separate overwritten-base identity.

Provenance source_frames records each source filename, exact CSV SHA-256, reordered flag, explicit-offset
bar-open semantics and closed_candles_verified=false. Existing base source_csv remains. Data-quality records
provide rows/range diagnostics. Hashes prove consistency with the read snapshot, not authenticity, intended
TF cadence, closed-bar status or prospective publication vintage. No full paths/account secrets are added.

Inputs/output remain CWD-relative where they were before. This release does not silently adopt installed-
project path semantics for the standalone research CLI. Other live/project data paths are unchanged.

### News-calendar request on both research paths
An explicit calendar is loaded regardless of additional frames. An unavailable requested path fails CLI
input validation instead of pretending no blocking event exists. Parse/IO/input errors exit before writing
research output. Existing global NewsGate defaults are not silently changed by this maintenance release.

For a single frame, a wrapper evaluates news at last bar-open plus the canonical timeframe duration, i.e.
the decision close, before running detectors. A blocked event returns no candidates. With no calendar or
no block, the original raw detector path and experimental flag are preserved. It does NOT introduce MTF
SignalFilter/RegimeRouter behavior into previously single-frame research. For MTF, the existing point-in-
time engine receives the actual calendar and canonical base/HTF names as before.

Provenance discloses calendar requested/source availability and whether coverage is required. A structurally
valid file/header-only calendar is not proof of complete historical events. Global optional coverage/fail-
closed policy remains unchanged; current calendar creation metadata and historical evaluation may also
have different vintages. This release fixes the ignored request, not every provider-coverage assumption.

The documented CLI declared-trials=0 means automatic candidate count and now maps explicitly to None;
negative counts are refused. Positive counts are passed through. Library trial-validation semantics are
unchanged, as are strategy/threshold selection and walk-forward training boundaries.

### Shared stored timestamp precision
The shared stored_stamp precheck now examines every dot/comma fractional run, covering alternate ISO clock
and offset forms before datetime.fromisoformat can truncate. Valid microsecond comma/compact legacy forms
remain supported. UTC normalization, canonical ID generation and schema versions do not change.

Stored values above six fractional digits now fail explicitly, even if the old parser would truncate them.
Reconcile against verified source evidence; blindly trimming digits can merge distinct identities. This
precision fix does not migrate/rewrite records or change the existing ambiguity/duplicate refusal rules.
Native aware timestamp inputs still use their existing microsecond/nanosecond guards.

### Strict calibration scoring
All supplied rows must be dict forecasts with finite nonboolean probability in [0,1] and a valid existing
binary outcome. Missing/non-finite/out-of-range/malformed records raise indexed ValueError instead of
shrinking the denominator. Bins require a genuine positive integer; booleans/fractional counts are refused.
Numeric-text probabilities are normalized deliberately, not confused with boolean forecasts.

Valid Brier/log-loss/ECE calculations, six-decimal output and epsilon-clipped log-loss endpoints remain
unchanged. Empty valid input still returns zero samples/null scores; generators remain supported. There
is no implicit exclude-invalid mode. Callers must reconcile or explicitly construct a justified evaluation
population outside the scorer; they must not reinterpret the error as successful empty evidence.

The actual walk-forward caller only constructs completed, point-probability forecast rows; its full suite
passes under strict scoring. This does not automatically attest calibration chronology, model training
vintage or statistical independence. Earlier fitted_through/provenance limitations remain.

### Strict atomic publication
Research JSON uses the shared atomic_write_json on a resolved requested path, preserving CWD-relative
output behavior. Strict NaN rejection occurs before replacement. Real failure-injection tests confirm
old evidence remains intact on replace failure and non-finite nested trade details; temporary files clean
up under the shared helper. Console summary printing is strict JSON too.

No swallowing/default success is added for unexpected analysis or persistence failures. These Linux
synthetic checks do not reproduce every native Windows AV/file-sharing/network filesystem failure.

## Validation and compatibility
45 new regression methods cover timezone/precision/alias/header/row/quote/duplicate/geometry/optional-cost
rules; preserved sorting/BOM/extra fields and exact hashes; timeframe declaration/canonicalization/auxiliary
validation; actual CLI/source metadata and single-calendar wiring; bar-close event timing; MTF argument
forwarding; trial mapping; strict scoring/binary/bin boundaries; atomic failure/no-write/CWD semantics;
and shared alternate ISO precision forms. CSV, production loader/scorer/writer/news functions and tiny
real CLI runs are exercised. Detector/engine wiring tests include mocks where noted; no native MT5/Tk.

1075 tests pass. Python AST/compile: 132 files. JavaScript checks: 2 standalone + 5 inline bundles. Source,
clean staging and ZIP-reconstructed verification are recorded in VALIDATION_REPORT_v2.5.34.txt. No previous
fixture assertions were weakened to admit invalid evidence. Build identity assertions advance to 2.5.34.

DB schemas remain web/paper/tracker 4/3/3. No histories/risk anchors/ownership bindings/audit heads are reset,
and no strategy, dependency or automatic execution is added. Stop launchers and back up/preserve the full
coordinated data set. Naive times require source-verified timezone/DST conversion, not blindly appending Z.

## Remaining enhancement gates
- Windows/Python/Tk/MT5 broker shadow startup/reconnect/stale feed, rollover/DST/spreads, demo-fill/cost/lot/
  margin reconciliation, concurrent scanner/checker/server soak and forced-kill WAL/backup recovery.
- Verify actual candle finality, TF cadence/session alignment, complete gaps, broker server identity and
  point-in-time source revisions. Exact CSV hashes/geometry do not establish those properties.
- Maintain complete historical calendar coverage/publication provenance and an explicit mandatory-news
  policy; a valid optional calendar file can still be incomplete. This CLI does not impose required
  coverage automatically or authenticate provider impact labels.
- Point-in-time calibration/model provenance, out-of-sample frozen research, dependence/multiple-trial
  assumptions and realized close-time/cash-equity evidence remain necessary. PASS is not execution authority.
- Other snapshot/legacy ingestion and result-writing paths are not certified by this bounded CLI pass;
  benchmark source sizes and audit their parser/publication contracts separately.
- Live MT5 SDK backtesting remains intentionally disabled because shared SDK ownership is unresolved.
  No claim is made that every possible software bug is removed or that the build is production-certified.
