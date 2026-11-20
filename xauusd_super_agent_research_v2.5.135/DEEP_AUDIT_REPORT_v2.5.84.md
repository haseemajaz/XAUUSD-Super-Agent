# Deeper corrective audit — v2.5.84

## Outcome and scope

Continues from the exact delivered v2.5.83 software ZIP, SHA-256 **efc0993242cbdb834e35f30de7f77e2836139f4847ac416075146c80f186f812**. All 504 baseline payload hashes, CRC and exact 505-member set were verified before isolated extraction. Prior audit evidence was separately verified against its internal manifest before frozen fixtures were reused.

Production logic changes are confined to **risk_manager.py**, plus build identity. This is a range-correction pass on the existing advisory sizing formulas, not a strategy enhancement or new risk model. It changes no dependency, risk setting, grade rule, geometry/freshness tolerance, lot-grid policy, daily-loss horizon, database schema, clock, ownership policy, saved anchor or stored financial history. No real account was connected, order placed or external alert fired.

Acceptance: **3,081 tests pass on source, clean stage and fresh extraction of the exact final ZIP**: 3,046 retained executed tests plus 35 new regression/control methods. Retained test bytes are unchanged except three build-version expectations; no retained assertion, fixture, tolerance or skip rule is weakened. This is bounded synthetic Linux evidence, not whole-software bug-free, security, target-platform, broker-fill or profitability certification.

## Reproduced issues and corrections

### 1. A representable risk budget could disappear before multiplication

The old expression equity*(risk_pct/100) could round a tiny positive percentage to zero during division, even when subsequent multiplication by large finite equity would produce a representable positive budget.

A probe uses the minimum positive binary64 risk_pct, equity 1e308, entry100/stop98/target104, zero spread and per-lot risk2e-20. The old plan rejects an invalid derived budget. The corrected plan recovers a budget near4.940656458412466e-18, rounds down to247 lots on a1-lot grid, reports risk4.94e-18 and the minimum positive risk percentage. The final risk remains within the recovered budget. This is an extreme synthetic range test, not a recommendation to configure tiny percentages or a claim about real gold broker specifications.

### 2. Finite per-lot risk could be lost through intermediate overflow

The old expression effective_stop_distance/tick_size*tick_value can overflow at division although the product is finite. For a2-price-unit stop, matching minimum-positive tick size/value, ordinary10000 equity and0.5% risk, the tick ratio cancels exactly to a2-per-lot risk. The baseline rejected it because the intermediate quotient was infinite.

A guarded exact-operand fallback now recovers the finite2-per-lot result. Both BUY and SELL controls produce25 lots,50 risk and0.5%. Conservative loss-tick-value precedence, zero-loss-value fallback and the configured half-spread-in-risk option remain intact. Broker minimum lots, symbol mismatch, grade, excessive spread and daily-loss guards still block when required.

### 3. Unbounded raw lots were rejected before a finite broker cap

The old risk_budget/risk_per_lot calculation could overflow and reject immediately, although the advisory lot submitted to rounding must first be bounded by volume_max and any positive volume_limit. An infinite intermediate quotient is not the submitted advisory quantity.

For a normal finite budget and tiny positive per-lot risk, the fallback compares the exact quotient with the already-validated finite broker cap before converting to float. The cap then passes through the unchanged _round_down decimal-grid policy. It does not bypass minimum volume, spread-adjusted geometry, broker stop distance, reported financial range or the final actual_risk<=risk_budget check.

Positive volume_limit and volume_max controls recover capped plans; a capped plan with an unreportable final risk percentage still rejects. Raw lots that genuinely round to zero remain blocked because they cannot satisfy the positive native minimum lot. No huge arbitrary quantity or infinity is emitted in an approved plan.

### 4. Final risk percentage could underflow at the wrong step

The old expression actual_risk/equity*100 can round the ratio to zero before multiplying by100. In a capped100-lot case with risk_per_lot equal to the minimum positive float and equity10000, actual risk is about4.9406564584124654e-322. The percentage is representable as5e-324 even though the intermediate division is not. The corrected percentage fallback retains that final positive result rather than rejecting it as zero.

The fallback operates on the existing computed actual_risk and equity, not a rewritten exact lot-product model. Actual risk multiplication itself, final budget comparison and normal percentage arithmetic are unchanged. A genuinely nonzero final percentage below float reporting range still rounds to zero and remains blocked rather than being published as flat or replaced with an epsilon.

## Compatibility and safety semantics

The new private helper uses Fraction to preserve the actual normalized binary64 operands through multiplication/division, then rounds only the final fallback result. It is called only after the old expression produces a nonpositive or nonfinite value and only with already-validated positive operands. True final overflow returns infinity internally for the existing fail-closed guard; it is never included in a returned plan. True final underflow returns zero internally and remains blocked.

Ordinary finite calculations deliberately stay on their existing path. This is not a general all-arithmetic exactness rewrite, an epsilon allowance, a decimal-currency reinterpretation or a change to native input normalization. The existing decimal-string lot grid is explicitly preserved. Last-bit decisions in other ordinary arithmetic, daily drawdown calculations or sizing comparisons are not newly certified as exact by this patch.

All preconditions and ordering remain: real/finite numeric inputs, positive prices/equity, directional geometry, valid R:R, state ownership/recovery, daily-loss cap, grade, spread, broker specification, tick grid and stop distance. No fallback repairs bad stored evidence or skips an earlier guard. The daily anchor can still be initialized through the existing ordinary plan path as before; tests of rejected range cases use pre-established temporary anchors and show no rewriting. Corrupt and missing-owned anchor controls fail closed without automatic recovery.

## Tests and independent evidence

- The exact new file contains35 methods. On unpatched v2.5.83,13 methods fail,13 pass as controls and nine tests specifically for the new private helper are explicitly skipped because that helper does not exist there. There are13 failure entries and no errors. Those counts are not13 separate defects. On the corrected source/stage/ZIP, all35 execute and pass, including all nine helper tests.
- The helper tests compare332 finite/extreme multiplication/division combinations against a4000-digit Decimal oracle, including recoverable range errors and true final range failures. The oracle does not use Fraction or import production arithmetic. The new-helper baseline skip applies only to the newly added test class; no retained skip changes.
- A public ordinary-plan test makes the fallback raise if called; the normal25-lot/50-risk/0.5% plan succeeds without it. BUY/SELL, tick-value precedence, half-spread policy, positive broker limits, minimum lots, wrong symbols, grade/spread blocks, daily loss, corrupt anchor and missing-owned-anchor controls are included. All returned plan JSON is serialized with allow_nan=False.
- All **3,717 prior frozen comparisons** are identical across baseline/final work/clean stage: detector144,execution79,calibration245,tick16,walk43,timed-artifact180,simulation150,calendar832,portfolio352,native1128,downstream-boundary548. The original core2041 contain2040 successful outputs and one expected simulation-range refusal per root. Native/downstream matrices intentionally include validation refusals, so3717 is not a successful-operation count. Frozen fixture/settings hashes are checked and no numeric tolerance is used for replay equality.
- Previous native midpoint and downstream boundary oracle results remain unchanged. Portfolio ledger dumps remain unchanged. These are regression compatibility checks, not a fresh independent certification of all prior financial arithmetic. Existing legacy synthetic replay warnings are retained in logs; syntax/output checks are not an absence-of-all-intermediate-warnings claim.
- Another **288 frozen sizing scenarios** comprise128 ordinary cases,64 per-lot recovery cases,32 budget/percentage recovery cases,32 capped-lot recovery cases and32 true-range refusals. All corrected outputs match the independent4000-digit Decimal oracle exactly, versus152 baseline matches. Work and stage outputs agree exactly. The oracle imports no production modules and explicitly preserves ordinary float arithmetic and the documented decimal-string grid while using Decimal for the exceptional transformations.
- Of those288 cases,128 previously blocked admissions are recovered, eight still-blocked cases change from an intermediate lot-count refusal to the correct final advisory-range refusal, and152 outputs remain identical. All128 ordinary cases are identical. All32 true-range cases remain blocked. These are targeted edge cohorts, not an estimate of real-world defect frequency or a claim of128 distinct bugs.
- Each sizing case establishes a valid temporary anchor before evaluation and checks its entire file bytes are unchanged afterward. The full state/error controls also exercise missing/corrupt ownership recovery. No user state, performance history or capital is modified.

## Release and deeper review boundaries

The review followed validated native broker constraints through risk budget, effective stop geometry, conservative tick value, broker caps, decimal volume flooring and final financial reporting. The saved-state load/bind path and daily-loss guard were inspected but are not rewritten. Adjacent native feed, scanner/history/publication protections from v2.5.82/v2.5.83 retain their code and compatibility evidence. No speculative strategy or recovery enhancement is mixed into the range correction.

Static parsing covers **196 Python files and seven JavaScript scripts** (two standalone,five inline). No direct order_send call is found; this source inventory is not a security or deployment certificate. Exact arithmetic is confined to exceptional paths; no universal throughput/latency guarantee is claimed.

Release membership is the previous504-payload whitelist plus the new regression file and three release documents: **508 hashed payloads and509 ZIP members**, including the self-excluded manifest. Runtime databases, logs, caches, credentials and audit-generated outputs are excluded. After extraction tests, all work/stage/extraction payload hashes, all504 baseline payload hashes, ZIP CRC, exact membership and archive SHA-256 are rechecked. Evidence includes source diff/inventory, probes, exact tests, fixture/settings hashes, replay outputs, independent oracle, state checks and final archive verification. Historical release notes are retained as history, not claims of work repeated anew.

## Before enhancements / deployment

Keep enhancements paused until authentic broker tick replay and native Windows/MT5 shadow acceptance pass. Synthetic extreme numeric ranges demonstrate arithmetic behavior, not realistic broker specifications, real fills, connection stability, profitability, production security or universal bug freedom. A recovered advisory plan is still manual/paper-only and must not be treated as broker execution approval.

Back up the runtime directory and financial evidence, then extract fresh into an isolated installation. Install declared requirements and run `python -m unittest discover -s tests` from the application root. Do not overwrite a running installation or rewrite historical outcomes/anchors to fit corrected results. Validate actual symbol specifications, identity, quote freshness, sizing, paper settlements and shutdown/recovery on the target terminal before resuming enhancements. Previously suspect records require explicit evidence-preserving review, not automatic migration.
