# Deeper corrective audit — v2.5.69

## Outcome

Corrected newly reproduced numerical and tracker publication-boundary defects. This pass explicitly includes a precision regression in v2.5.68's standard-deviation helper; the preceding build was not a whole-software or bug-free certification.

**Full suite: 2,428 tests pass — 2,369 retained plus 59 new regression/control methods.** Three old test files only update build identity. No retained test method, assertion or fixture is removed, skipped or weakened.

## Findings and corrections

| Finding | Reproduction and correction |
|---|---|
| Standard deviation centered on a rounded mean | For two adjacent prices near 100, v2.5.68 reported approximately 1.00486e-14 instead of the correct half-gap, approximately 7.10543e-15. The mean rounded to an endpoint before deviations were computed. Exact-operand Decimal mean/variance/square root now round only the final result. Also covered at huge and subnormal magnitudes. |
| Subnormal midpoint double rounding | The midpoint of the smallest positive float and twice that float should round to the even upper endpoint. Halving the difference first rounded it to zero. Exact-operand averaging fixes the reproduced case without inventing epsilon prices. |
| HTF close-position threshold absorption | One-ULP positive ranges could lose the existing 65%/35% structural point because adding the threshold rounded it to the close. Compare the measured normalized position with the same percentage thresholds. Flat ranges remain neutral. |
| Impossible EMA drift | In a 60-row one-ULP history near 1e16, pandas weighted-sum EMA200 exceeded every observed close and contributed false bearish evidence. Scoped signal-filter EMA calculations now use the first-observation-seeded delta recurrence `previous + alpha * (current - previous)`. The spans, adjust=False seed and decision thresholds are unchanged. |
| Invalid incoming tracker data published old pending work first | A deliberately interrupted publication left a valid committed pending event. A subsequent invalid geometry/duplicate/future/state packet was rejected only after the old queue had been delivered and acknowledged. A complete consumed-field validation/normalization pass now happens before that recovery/publication boundary. Explicit recovery and valid retries remain supported and deliver once. |
| Missing gap list counted as observed absence | A timeframe object without fair_value_gaps defaulted to an empty list and could expire an existing zone. An observed timeframe must now contain an explicit list. A missing timeframe still means unobserved; an explicit empty list still advances absence/expiration policy. |
| Scalar/serialization mismatch | Tracker geometry could accept NumPy complex/boolean coercions, while numeric strings, Decimal or datetime values could pass identity parsing but remain unnormalized in persisted records and fail serialization. Consumed values are validated as real scalars, converted to native floats/integers or UTC ISO text, and checked before any pending publication. Optional quality/fill metrics must be within [0,100]; touch count must be a nonnegative integer. |
| Formation time truncation collided identities | Two formation timestamps differing only in nonzero nanoseconds produced the same datetime-microsecond zone ID. Tracker identity/storage remains microsecond-based: finer nonzero precision is now rejected before mutation, rather than silently truncated. Microsecond times, timezone aliases and finer textual fractions containing only trailing zeros remain supported. |

These are related defect families, not a claim that every failing assertion represents an independent production bug. The initial 41-check reproduction run had 21 failures, 4 errors and 16 passes. The final 59-method suite includes added positive controls, mirrored cases and new-helper contracts; all pass on v2.5.69.

## Tracker durability and compatibility

- Schema remains 3; valid microsecond zone hashes retain their old construction. No schema migration, historical rekey, deletion, or automatic repair is introduced.
- Normalized future records can serialize numerical strings/Decimal prices as native floats, and formation datetime objects as UTC ISO strings. Existing committed audit payloads/receipts are not rewritten into the new format.
- Incoming packet rejection leaves committed tracker state, event mirror and audit bytes unchanged in the fault-injection tests. Existing lock-file creation is still permitted; this is not a promise of no filesystem activity at all.
- Explicit recover_zone_tracker and valid update retries still deliver committed events once. Retained process/crash/receipt tests exercise the existing recovery mechanisms. The change does not claim a transactional two-file/audit commit.
- Input capture is owned for consumed values, but is not atomic against concurrent external mutation of arbitrary caller objects.
- **Upgrade caveat:** an existing tracker record with nonzero sub-microsecond formation time is now rejected. Do not hand-edit its identity, discard the state or pretend earlier merged zones can be recovered automatically. Back up the state and audit chain for a verified recovery review. Broader candle-analysis modules can still accept nanosecond indices; that does not make the tracker nanosecond-capable.

## Frozen replay and reviewed differences

Reused the same six SHA-256-frozen 240-row synthetic fixtures from the preceding audit: ordinary trend, ordinary choppy, three-decimal prices, flat, tiny-scaled and huge flat. Replayed eight paths: candle matrix, SMC, Fibonacci/FVG analysis, FVG research, playbook ADX, Heikin-Ashi, signal-filter regime and HTF bias. All 48 corrected module/case combinations complete successfully and serialize finite JSON.

On these controls:
- Matrix, SMC, Fibonacci/FVG, FVG research, playbook ADX and Heikin-Ashi results are identical before/after.
- All HTF bias outputs and regime names are identical before/after.
- Scoped signal-filter EMA numbers differ by floating arithmetic roundoff: up to approximately 1.6e-11 on ordinary/three-decimal fixtures and 1.4e-26 on the tiny-scaled fixture.
- The targeted one-ULP/subnormal/fault-injection cases deliberately change as described above.

These are synthetic controls, not actual broker candles or broker fill evidence. Identical classifications in six fixtures are not exhaustive strategy equivalence or proof of profitability. Other modules still contain their own historical numerical conventions; the stable EMA correction is scoped to signal_filter.py, not a claim that every EWM implementation was replaced.

## Verification and release integrity

Baseline v2.5.68 ZIP SHA-256: `890505e03e51179aac58dfd8a51ba988db15b47fb2ab5b558947cde07c55332d`. Its CRC and all 444 manifest payload hashes were verified before creating isolated baseline/patch copies. The original ZIP remains unchanged.

- New source regression suite: 2,428 tests pass.
- Clean-stage and exact re-extracted final ZIP suites: see VALIDATION_REPORT_v2.5.69.txt and evidence logs.
- 181 Python files parse; 2 standalone JavaScript files and 5 inline scripts pass syntax checks.
- Direct non-test order_send AST calls: 0 found. This scoped scan does not exclude all dynamic paths.
- Final ZIP has an exact-membership manifest and companion SHA-256 checksum. Manifest excludes itself; runtime logs, databases, caches and audit dependency binaries are excluded.
- Linux environment: Python 3.13.14, pandas 3.0.6, NumPy 2.5.3, SciPy 1.18.1, Flask 3.1.3, Flask-CORS 6.0.5, Werkzeug 3.1.9.

## Remaining enhancement gates

1. Back up persistent state and audit evidence; use a fresh extraction and avoid concurrent writers sharing scanner state.
2. Real frozen broker-data replay and review of changed precision-boundary evidence are still required. Existing historical evidence is not automatically rewritten.
3. Native intended-broker Windows/MT5 shadow tests remain unperformed: reconnect/account changes, symbol digits, stale/forming bars, rollover/DST and spreads need verification there. Linux tests with stubs do not establish broker integration.
4. This is not an exhaustive security, concurrency, calendar, indicator or storage certification. No live-order capability, strategy optimization, risk-threshold change or profitability assessment was added.

**Recommendation:** v2.5.69 is a corrective build for real-data replay and broker shadow validation. Keep feature enhancements paused until those gates are met. Passing tests support the tested contracts, not a bug-free or safe-real-money claim.
