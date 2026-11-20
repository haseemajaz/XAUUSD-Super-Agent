# Pre-enhancement audit — v2.5.65

## Scope and baseline
This pass audits candle-matrix building and the opposing-evidence gate, including numeric contracts, metadata consistency, threshold precision and owned selected-frame inputs. It does not certify all software bugs removed or broker readiness/profitability.

Baseline v2.5.64 archive SHA-256: `7ab01d5e657c8df96252b9b44b2c84a3da0b4fc3deedff2226f37b1d076a5072`.
CRC, exact archive membership, all 424 manifest payloads and corresponding working baseline payload hashes were verified before isolated work. The preceding delivered baseline complete suite passed 2,169 tests.

## Reproduced findings
| Finding | Mechanism/evidence | Correction |
| --- | --- | --- |
| NaN gate bypass | NaN coverage/consensus comparisons evaluated false and BUY gate passed | Validate finite scalar domains before decisions |
| Implausible or fabricated metadata accepted | Coverage 110 passed; counts/weighted scores were not checked | Enforce bounds and cross-check declared requirement metadata |
| Unknown frames claimed ready | H2 acquired generic weight and reported 100% coverage | Explicit supported timeframe labels |
| Empty configuration silently defaulted | Explicit [] became all default timeframes | None-only defaulting; reject empty/string requirements |
| Rounded threshold changed decisions | Consensus -27.96 became -28 and blocked BUY; a physical candle score approximately -17.96 rounded to -18 and triggered the HTF block | Preserve row/aggregate decision values unrounded |
| Numeric text accepted only partway | Numeric OHLC was computed but rule evaluation still used original text and failed subtraction | Normalize owned numeric frames for all consumers |
| Precision/type/ownership gaps | Candle price/ATR/EMA exports rounded to cents; malformed short histories and mutable batch inputs were inadequately handled | Precision-preserving outputs and owned validated selected frames |

The implementation validates scores in [-100,100] and coverage in [0,100]. Declared row timeframe/bias must match the key and score. Where requirements are provided, actual counts and configured weights determine the consumed coverage/consensus after consistency checking; supplied available/alignment/conflict/bias metadata are checked when present. A small 1e-9 absolute/1e-12 relative comparison tolerance handles float representation; decisions consume the recalculated values, not the near-tolerance supplied aggregates.

## Verification
45 new regression methods exercise malformed numeric gates/rows, inconsistent full metadata, container/types/labels, requirement defaulting, legacy minimal adapters, exact and near score thresholds, precision, numeric text, short-history readiness, canonical timezones, immutability and whole-batch capture. Cases overlap and must not be counted as independent production bugs.
Existing regression assertions/fixtures were retained; three prior test files only change expected build identity. Full suite consists of 2,169 retained tests plus 45 new methods. Source/stage/extracted-archive, syntax and release integrity results are recorded in VALIDATION_REPORT_v2.5.65.txt.

## Explicit remaining limits
1. Minimal attribute adapters without requirement metadata remain supported for compatibility. Their numeric domains are validated, but coverage/consensus are supplied by a trusted caller, not proven from frame counts. A valid numeric/full matrix can also contain invented scores: this is contract consistency, not authenticated market evidence.
2. Index/OHLC validation is not a timeframe-cadence, gap, future-cutoff, closed-candle, age or broker/server identity check. Generated time and row timestamps are not freshness attestations in the gate. Upstream market-data readiness remains required.
3. The aggregate 70% coverage policy still tolerates some missing frames. Absence of a local or named HTF row is not independently turned into a new veto; no new missing-data policy was introduced.
4. Selected frames are validated/copied before evaluation, but capturing is not atomic against mutation during copying. Optional/unselected data and malicious custom hooks are not certified. Private helpers are not independent provenance boundaries.
5. Candle rule definitions, their fixed numerical tolerances, range-position denominator floor and component/display rounding are unchanged. Only decision row/aggregate scores and price/ATR/EMA evidence retain raw precision; full arbitrary-price-scale invariance is not claimed.
6. Previously rounded or inconsistent full matrices may now reject. Rebuild using the current builder rather than treating old persisted JSON as freshly verified gate evidence. Native consumers need replay around threshold boundaries.
7. No Windows/MT5/intended-broker demo, rollover/DST/reconnect or long broker soak was run. Passing Linux regressions is not platform integration certification, profitability evidence or elimination of all bugs.

Thresholds, weights, strategy definitions, risk sizing and schemas remain unchanged: web/paper/tracker 4/3/3, OHLC manifest 1 and Monte Carlo 1. No migration, historical repair or execution capability added; static direct order_send checks are scoped and do not prove absence of every possible dynamic execution path.

Keep enhancements paused pending frozen replay and broker shadow evidence. Back up existing state, extract fresh and avoid multiple scanner processes sharing writable state.
