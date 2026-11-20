# Deeper corrective audit — v2.5.81

## Outcome and scope

Continues from the exact delivered v2.5.80 ZIP, SHA-256 ddb72c3a33e0d11e46c805e54099925cb7ffbd86066bc791aa9e4119ee4a5eb7. CRC, exact member equality and all 492 baseline payload hashes were verified before isolated extraction. The prior evidence ZIP was separately verified against its internal hashes before frozen fixtures were reused.

Production logic changes are confined to **portfolio_risk.py**, plus build identity. This pass corrects the application of existing exposure and weekly-loss limits to validated native numeric evidence. It does not change the limit settings, strategies, pricing/sizing formulas, dependencies, ledger schema, lifecycle clocks or execution capability. It does not rewrite stored P&L, recalibrate a model or repair financial history automatically.

Final acceptance: **2,950 tests passed** on source, clean stage and a fresh extraction of the exact final ZIP: 2,910 retained executed tests plus 40 new regression/control methods. Archive integrity and all 496 payload hashes are checked after extraction testing. This is a bounded corrective audit, not whole-software bug-free, production security, broker-fill or profitability certification.

## 1. Weighted weekly losses could disappear before aggregation

The prior code multiplied each stored pnl_r by its risk percentage as a float, then passed those rounded products into the already careful finite_sum helper. That helper cannot recover information lost before it is called.

Six valid LOSS rows with risk_pct=1e-200 and pnl_r=-1e-124 produce individual products smaller than the minimum binary64 subnormal. Each rounded to negative zero, and the old guard reported a flat weekly result and allowed admission even with the minimum positive weekly-loss limit. Their exact combined loss exceeds that limit and has a representable nonzero diagnostic.

The aggregate now preserves native operands with Fraction through multiplication and summation, then converts only the final totals to floats for reporting. Six such losses correctly trigger the weekly-loss cap and report -5e-324 rather than zero. This is correction of arithmetic information loss, not a new loss horizon or risk formula.

Positive EXPIRED marks are still censored before multiplication; they cannot offset resolved losses. Negative EXPIRED marks remain included. ERROR zero remains neutral. The full validated row snapshot, UTC week membership, native stored-type/sign checks and primary unapproved-plan precedence remain unchanged.

## 2. Intermediate overflow could reject a finite net result

A WIN with pnl_r=1e308 and risk_pct=2 and an opposing LOSS with the same magnitude each overflowed during float multiplication. The old guard refused their aggregate even though the exact net is zero. Adding a third half-percent-risk loss should yield -0.5%, not an unknown total.

Exact multiplication/summation now recovers the finite net and any residual. Zero is accepted only when the exact total is actually zero. A final total genuinely outside finite reporting range still fails closed, returning unknown financial metrics. No infinity cancellation, clipping or invented flat replacement is used. Row order does not change the aggregate.

## 3. Rounded exposure and loss diagnostics were unsafe comparison inputs

The old open-risk check added proposed risk to an already-rounded open total. An existing 1% exposure and any positive subnormal proposed risk rounded back to 1% and passed a 1% cap. An additional tiny existing position could disappear in the first aggregation round too.

Open exposure plus proposed risk is now compared as exact native operands against the normalized configured cap. A total strictly above the cap is blocked; exactly representable equality remains allowed. Weekly losses likewise compare the exact aggregate against the normalized loss limit, retaining the existing inclusive loss boundary.

This also prevents a new false block from simply comparing the corrected rounded weekly diagnostic: four tiny losses can round to the same displayed -5e-324 as the configured minimum limit, while their exact combined magnitude is still below that limit. They remain admissible if all other gates pass. The six-loss case is correctly blocked.

### Important compatibility distinction

Diagnostics remain ordinary finite binary64 JSON numbers, not arbitrary-precision financial amounts. A rounded diagnostic can appear equal to a limit even though exact operands place the decision on one side of it. Decisions are not reconstructed from the display value. No schema or public field is added.

Native floating operands are interpreted as their actual binary64 values, consistent with their existing normalization; no new decimal-currency interpretation or epsilon tolerance is introduced. A targeted example is stored 0.9 plus proposed 0.1 against a cap of 1.0: those two native floats sum exactly to slightly more than 1.0 even though rounded addition reports 1.0. The corrected guard blocks that edge. Binary-exact 0.5+0.5 against 1.0 remains admissible. This deliberate boundary behavior is tested and documented, not hidden as an output-identical change.

## 4. Nonzero results below reporting range must not look flat

A single risk_pct=1e-200, pnl_r=-1e-200 row has a nonzero weekly contribution but no nonzero float representation for the final total. Rather than publish zero and imply no observed loss, the guard now rejects admission with unknown financial metrics and an explicit below-reporting-range reason. The same rule applies to an unreportable nonzero positive aggregate.

Exact cancellation to zero remains valid, including cancellation of tiny contributions. This is a fail-closed representation boundary, not proof that every such financial source is fraudulent or a recommendation to rewrite its evidence. Invalid stored data continues to fail before exact arithmetic; the ledger instance is not permanently poisoned by a rejected calculation.

## Tests and independent evidence

- Final exact new-test reproduction on v2.5.80: 40 methods, **16 nonpassing methods and 24 passing controls**, with 16 failure entries and no errors. These are test methods, not 16 independent production defects. The final regression file passes all 40 methods after correction.
- An initial new session-limit control incorrectly placed its opening one minute before the 12:00 UTC session boundary. It was corrected to a same-session opening; no retained test or production session policy changed. The initial targeted failure log is retained as harness provenance, not a production defect.
- All retained test payloads are byte-identical except three build-version expectations. Static method/assertion inventories and exact diffs are included. No old assertion, fixture, skip rule or tolerance is weakened.
- All **1,689 prior frozen scenario comparisons** are identical between baseline, final work and final stage: 245 calibration, 144 detector, 79 event, 16 tick, 43 walk-forward, 180 timed artifacts, 150 simulation settings and 832 calendar cases. Each root has 1,688 successful outputs and one required true simulation-range refusal; these are comparisons, not 1,689 successful executions. Fixture/settings hashes are verified and no numeric output tolerance is applied.
- A further **352 frozen temporary-ledger cases** match an independent 4000-digit Decimal oracle exactly for admission, reason category, rounded financial diagnostics and counters. The oracle imports no production modules and uses exact binary64-to-Decimal operands, not the Fraction implementation under test. All ledger dumps remain unchanged.
- Baseline oracle agreement is 301/352; patched agreement is 352/352. Overall, 51 cases have corrected diagnostics or decisions, and 26 admission decisions change. Of 256 ordinary seeded cases, 238 are identical and 18 have corrected diagnostics, with **no ordinary seeded admission changes**. The remaining 64 range and 32 targeted cases deliberately stress boundaries; the explicit ordinary 0.9/0.1 edge is in the targeted group. All streak/session counters stay identical.
- Tests separately preserve censoring, exact boundary inclusion, row-order invariance, prior-week exposure, UTC week/offset membership, native stored-type/sign validation, session/open-count limits, loss-streak cooldown, JSON finiteness, read-only evidence and recovery of a usable ledger after aggregate rejection.
- A 10,000-row neutral-ledger smoke test repeats actual guard evaluation three times with correct hand-checkable zero exposure/P&L and unchanged ledger dumps. Before/after timings are recorded as informational measurements, not an all-workload performance certificate. Exact arithmetic adds work; no new admission budget or workload cap is asserted.
- Python AST, standalone/inline JavaScript syntax and scoped direct non-test order_send checks are release gates. A scoped static search is not dynamic execution or comprehensive security proof.

## Peer scope and remaining gates

Related review traced stored-type validation, weekly UTC filtering, positive censored-mark exclusion, open exposure, proposed-plan normalization, guard snapshot locking and prior cooldown range handling. The earlier native-number, calendar, health and broker corrections remain unchanged. Trade-checker timing, generic sizing and risk-manager arithmetic were read as adjacent context but are not declared exhaustively verified by this pass. No speculative refactor is included.

Back up runtime databases, models, configuration and research evidence, then use a fresh extraction. Do not merge over runtime data or silently alter rejected P&L/risk records into apparent validity. Preserve original source evidence and investigate its verified origin deliberately.

No broker session or live-money order was used. Recorded execution is Linux Python 3.13.14 with the audit dependency set. Representative real broker candle/tick replay, environment-specific installation and sustained native Windows/MT5 shadow acceptance remain outstanding. Live-server backtesting stays disabled and no live-order capability is enabled.

Keep enhancements paused until those acceptance gates complete. Finite synthetic tests cannot establish the absence of every remaining bug, source authenticity, fill realism, profitability or production security.
