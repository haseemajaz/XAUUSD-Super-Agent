# Deeper corrective audit — v2.5.79

## Outcome and scope

Continues from the exact delivered v2.5.78 ZIP, SHA-256 b9391c561073ed03d5206970fbf93bd70dcb59da956c15bed9e48f6168b5a513. CRC, exact archive membership and all 484 baseline payload hashes were checked before isolated extraction. The prior evidence bundle was separately checked against its internal hashes before frozen fixtures were reused.

This is a bounded safety-boundary audit, not certification that the entire application is bug-free, secure, profitable or broker-ready. Production edits are confined to health_monitor.py, risk_manager.py, portfolio_risk.py and runtime_identity.py, plus build identity. The existing research_statistics.finite_number validator is reused rather than adding a divergent scalar policy. No dependency, trading strategy, model, ledger schema, simulation formula, order capability or historical evidence migration is added.

Acceptance: **2,870 tests passed** on source, clean stage and an extraction of the exact final ZIP: 2,830 retained executed tests plus 40 new methods. All final payload hashes and the archive checksum are verified after extraction tests. The evidence bundle supplies detailed logs, before/after probes, the exact source patch, fixture hashes and replay outputs.

## 1. Invalid health input could fabricate a healthy scanner

HealthMonitor.tick used observed_at or the current UTC clock. Explicit False, zero and empty values therefore refreshed the last-tick timestamp instead of being rejected. This could make a monitor with no valid tick appear fresh. A datetime with a non-None tzinfo whose utcoffset returned None also passed the old awareness check and was interpreted using a local-time assumption during conversion.

Only None now selects the current clock. Explicit invalid values raise ValueError before state mutation. An accepted timestamp must be a datetime with an actual UTC offset, then is normalized to UTC. This does not add an out-of-order-tick policy, ISO-text timestamp support or a new submicrosecond contract.

HealthMonitor.cycle also coerced True to 1.0, NumPy complex values to their real component and zero-dimensional arrays to scalars, then cleared consecutive_errors. Reproduction starts with three errors and shows cycle(True) or a complex/array duration changing the monitor to healthy. The same coercion gap affected both health thresholds. Oversized integers leaked OverflowError rather than the public validation exception.

Thresholds and durations now use the existing finite real-scalar adapter before domain checks or mutation. Invalid cycle updates leave both the prior latency and error count intact, including a simultaneous slow-cycle/error warning. Genuine successful nonnegative cycles still clear errors; zero is still valid. Thresholds must remain positive. Numeric strings and supported Decimal, Fraction and NumPy real adapters are retained. Existing stale-tick, one-second future allowance and candle-readiness policies are unchanged.

## 2. Trade-risk configuration and equity binding shared the defect

RiskConfig rejected booleans but otherwise called float directly. NumPy complex risk_pct=0.5+2j was accepted as 0.5, silently discarding the imaginary component; a scalar array was accepted similarly. Oversized integers leaked OverflowError. Account identity binding had the same coercion gap: complex/array equity could become a persisted daily anchor, and conversion could be repeated on the caller object.

All five arithmetic configuration fields and binding equity now use the shared finite_number validator, once per value. Existing field domains and identity/adoption permissions remain. Valid numeric-text configuration and binding adapters are retained deliberately; this pass does not reinterpret them as corrupt stored evidence. Invalid binding equity is rejected before locks/state loading/writes or owner changes. Tests verify both absence of a new anchor and byte-for-byte preservation of an existing owned anchor.

Valid explicit legacy adoption still preserves the old day and equity anchor rather than resetting loss history. Configuration normalization is not applied to native-only trade geometry inputs, so build_plan's established input contract is not broadened.

## 3. Corrupt oversized daily anchors escaped fail-closed recovery

A syntactically valid saved JSON number with 401 decimal digits reaches float conversion as a Python integer. The old recovery handler did not catch OverflowError, so constructing RiskManager or refreshing it before the next plan raised outside the normal invalid-state path.

Saved equity conversion now uses the same finite validator, which translates unrepresentable values to ValueError. Existing recovery handling clears untrusted in-memory anchor state and records the invalid-state reason. Plan generation rejects; explicit ownership adoption also rejects. The original file remains unchanged, and no fresh anchor or fabricated daily-loss history is written. Tests cover startup, external corruption after a valid plan, and adoption refusal.

This does not impose a new persisted-file schema: legacy numeric-text anchors and the pre-existing ISO day parser remain supported. Existing duplicate-key, nonpositive/nonfinite, future-day and ownership guards remain. No automatic repair, rewrite or migration of financial evidence occurs.

## 4. Analogous portfolio and quote-freshness paths were corrected

The neighboring portfolio configuration converted its two loss/exposure limits and cooldown through float, accepting the same complex/array projections and leaking range exceptions. These fields now share real-scalar validation, while their existing domains and integer count-limit rules remain.

Portfolio admission separately converted plan.risk_pct with float. An approved plan carrying NumPy complex 0.5+3j or a scalar array was accepted in an otherwise clean ledger; a huge integer raised instead of returning a blocked decision. Shared validation inside the existing guarded conversion now blocks malformed risk with the normal invalid-risk decision. No trade row is written. Numeric-text and supported real numeric adapters remain accepted; approved-is-True and all exposure, weekly-loss, cooldown and session policies are untouched.

require_fresh_tick used a similar threshold adapter, including acceptance of NumPy booleans. Its threshold now uses shared validation before age comparison, retaining numeric adapters, positive domain, inclusive age limit and one-second future allowance. Tick dictionaries are not modified. No caller timestamp or quote is invented.

## 5. Finite oversized cooldowns still crashed admission

The adjacent range review then found a separate issue beyond scalar type validation. A finite positive loss_cooldown_hours of 1e12, 1e20 or 1e308 passes the existing configuration domain but overflows timedelta construction when a qualifying loss streak activates the cooldown. The old guard raised OverflowError rather than returning a decision. A five-case baseline probe records three crashes plus ordinary two-hour and zero-hour controls.

The existing timedelta comparison remains authoritative for representable durations, including its microsecond rounding and exact expiry boundary. If a validated positive duration exceeds timedelta's range, the guard returns the same cooldown-active block: that duration is longer than every age representable by two valid datetime objects. No clipping, made-up timestamp or arbitrary maximum setting is introduced. A huge cooldown with no qualifying streak still permits an otherwise valid plan. Tests preserve zero cooldown, normal cooldown, one microsecond before expiry and exact expiry, and verify trade rows remain unchanged.

## Evidence and independent compatibility checks

- Exact final new-test reproduction on v2.5.78: 40 methods, **21 uniquely nonpassing methods and 19 passing controls**. There are 55 failure entries and 66 error entries because many methods contain repeated subtests; these are not 121 independent production bugs. The complete final file passes after correction.
- Every retained test payload is byte-identical except three build-version expectation files. Retained method/assertion inventories, unchanged fixtures and the exact source diff are included; no old assertion, fixture, skip rule or tolerance was relaxed.
- A separately scripted **294-case matrix** crosses 14 arithmetic/admission boundaries with 15 invalid and six supported scalar representations. All 294 patched classifications match the intended domains, versus 189 on the baseline. It also asserts no side effects on rejected cycle and equity-binding inputs. This is finite input-domain coverage, not exhaustive fuzzing or a security audit.
- All **857 frozen scenario pairs are identical** between v2.5.78 and v2.5.79: 245 calibration, 144 detector, 79 event, 16 tick, 43 walk-forward, 180 timed-artifact and 150 simulation cases. There are 856 successful outputs and one deliberately refused true simulation overflow, unchanged in both versions. These are 857 comparisons, not 857 successful runs. No numeric tolerance masks output differences.
- Final-stage scenario outputs equal reviewed working-copy outputs, and the final-stage scalar matrix repeats 294/294. Fixture/settings hashes are checked. These fixtures are synthetic compatibility checks, not real broker data or proof of forecast quality.
- Python AST and standalone/inline JavaScript syntax checks run on the release stage. A scoped AST search finds no direct non-test order_send calls; this is not proof against every possible dynamic call or security defect.
- Reviewed nearby recovery/runtime paths include risk ownership/anchor preservation, portfolio ledger fail-closed checks, runtime lease ownership and atomic-write replacement behavior. No speculative refactor or change to atomic-write default serialization was made. An exploratory deeply nested JSON probe did not reproduce a recovery failure, so no recursion-handler change is claimed or included.

## Deployment and remaining gates

Back up databases, models, configuration and research evidence before using a fresh extraction. Do not merge over runtime data or silently edit corrupt risk-state files into apparent validity. A rejected anchor requires deliberate verified recovery, preserving original evidence and daily-loss context.

The documented suite runs on Linux/Python 3.13.14 with the recorded audit dependencies. Native Windows locking/MT5 desktop interaction, representative real broker candle/tick replay, environment-specific dependency installation and sustained shadow-operation acceptance are not completed by this audit. No broker connection or live order was used. Live-server backtesting remains disabled and no live-order capability is enabled.

Keep enhancements paused until the broker/deployment/shadow gates are completed. Passing these finite tests does not establish absence of all bugs, fill realism, data authenticity, investment performance or production security.
