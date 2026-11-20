# Deeper corrective audit — v2.5.80

## Outcome and scope

Continues from the exact delivered v2.5.79 ZIP, SHA-256 aeeb4610ec5fffd4c6f677a05689cf383117334b64270ab7d21b46be5f3ebb77. Before extraction, CRC, exact member equality and all 488 baseline payload hashes were verified. The prior audit evidence ZIP was separately checked against its internal hashes before fixture reuse.

Production changes are confined to news_gate.py, broker_spec.py and risk_manager.py, plus build identity. This pass corrects input validation/fidelity and error handling; it does not optimize a strategy, alter the news policy, add dependencies, migrate stored financial history or enable orders. The existing shared finite_number helper is reused for calendar numeric configuration.

Final acceptance: **2,910 tests passed** on source, clean stage and a fresh extraction of the exact final ZIP: 2,870 retained executed tests plus 40 new regression/control methods. Archive integrity and all 492 payload hashes are checked again after extraction testing. This is bounded evidence, not whole-software bug-free, production security, broker-fill or profitability certification.

## 1. Calendar settings repeated the lossy scalar-coercion defect

NewsGate converted before/after windows and maximum source age directly with float. NumPy complex values could lose their imaginary component and zero-dimensional arrays could become scalars. Reproduction uses minutes_before=0+30j with a USD/HIGH event ten minutes ahead: the configuration is accepted as a zero-minute window and the event is not blocked, rather than the invalid configuration being rejected. The source-age setting had the same acceptance gap.

All three fields now use finite_number before their existing domain checks. Booleans, complex values, arrays, temporal values, missing/container values and nonfinite/unrepresentable scalars are rejected as ValueError. Numeric strings and supported Decimal, Fraction and NumPy real/integer adapters remain accepted. The before/after domain is nonnegative, while maximum source age stays strictly positive. Finite windows too large for timedelta remain explicitly rejected as before.

No window length, filter, timestamp input contract, fail-open/fail-closed source policy or coverage requirement changes. The existing timedelta conversion and microsecond rounding remain, including zero windows and inclusive endpoints. A calendar read with rejected configuration does not rewrite the CSV or its hash-bound metadata sidecar. Constructor failure is not silently replaced with a permissive gate by this patch; retained scanner tests cover the surrounding behavior.

## 2. Broker integer constraints were changed before validation

normalize_symbol_spec ran every numeric field through float and then checked is_integer for integer fields. An original native integer 2**53+1 therefore became 9007199254740992. The same affected trade_stops_level, trade_freeze_level and digits. An exact rational with a fractional part at that scale could round to an integral float and be accepted even though the original value was not an integer.

The shared finite/native/range validation still runs, but integer construction and equality checks now use the original operand. Integral native inputs retain their exact integer value; fractional operands are rejected rather than truncated or rounded into authority. The normalized output is a Python int suitable for existing JSON consumers. A caller-supplied float retains its actual already-rounded float meaning; the code does not invent precision lost upstream. Float-valued broker fields still normalize to float. Mapping inputs are not mutated.

Tests exercise both the shared normalizer and the actual MT5Feed.get_symbol_spec code under the retained SDK stub. Native feed output preserves exact integral constraints and returns unavailable for fractional constraints. No real SDK or broker connection is involved. The extreme integers/rationals are synthetic boundary evidence, not a claim that a normal broker supplies out-of-range 64-bit-plus stop levels or that broker distance multiplication is now exact arbitrary-precision arithmetic. Existing broker fields/domains are not expanded.

## 3. Negative native broker evidence could disappear into negative zero

The peer precision check also reproduced Fraction(-1,10**400) becoming -0.0 during float conversion. Because -0.0 < 0 is false, optional nonnegative broker fields such as volume_limit, point, trade_tick_value_loss and trade_contract_size could accept an originally negative value as zero. Required-positive fields were already rejected after conversion; optional-zero fields exposed this specific gap.

broker_number now rejects a negative native operand before conversion. This preserves the established nonnegative domain without letting underflow erase its sign. It does not introduce an epsilon, minimum lot/risk, fabricated positive value or new upper limit. Actual zero, including a caller's already-zero signed float, retains its existing zero meaning where the field allows it. Positive optional values that round to zero follow the existing float representation policy; no general arbitrary-precision broker model is claimed.

## 4. Oversized native inputs escaped guarded plan validation

RiskManager.build_plan checked Real and boolean types but converted accepted native operands without guarding float range. A 401-digit integer in entry, stop, target, equity or spread raised OverflowError instead of returning an unapproved plan. The private _round_down validator and shared broker_number also leaked conversion range exceptions.

Plan conversion now catches TypeError/ValueError/OverflowError and returns an unapproved finite, serializable plan before daily anchor establishment or mutation. Tests also preserve an already-established anchor byte-for-byte after invalid inputs. Broker and private rounding validators normalize conversion range failures to ValueError, matching their validation contract. Native-only plan/broker/rounding contracts are not broadened to accept numeric strings or Decimal objects. Calendar/configuration adapters remain a distinct, intentionally text-compatible boundary.

The lot-floor formula, volume grid, daily-loss arithmetic, equity history, risk percentage, price geometry and actual sizing calculations are unchanged. No supplied financial file is automatically repaired or re-anchored.

## Regression and independent evidence

- Final exact baseline reproduction: 40 new methods run; **22 unique methods nonpassing and 18 passing controls**. There are 47 failure entries and 21 error entries because methods contain repeated subtests; these are not 68 independent production bugs. All 40 methods pass after correction. An earlier 39-method source run and targeted log are retained as intermediate provenance, not final acceptance.
- All prior test payloads remain byte-identical except three build-version expectations. Static method/assertion inventories, unchanged fixture hashes and the exact patch are included. No retained assertion, skip, fixture or tolerance is weakened.
- All **857 prior frozen scenario comparisons are identical** across v2.5.79, final working copy and final stage: 245 calibration, 144 detector, 79 event, 16 tick, 43 walk-forward, 180 timed artifact and 150 simulation. Each side has 856 successful outputs and one required true simulation-range refusal. This is 857 comparisons, not 857 successful runs. No numeric output tolerance is applied.
- A further **832 deterministic calendar comparisons** span four before windows, four after windows, thirteen event offsets and both eligible/ineligible currency/impact labels. Baseline, final work and final stage outputs are identical and all match independent interval/filter inclusion expectations. New tests separately cover source age, unavailable sources, CSV sidecars and microsecond edges.
- A seeded independent exact-rational contract matrix checks **1,752 broker integer cases** across the three integer fields, including native large integers, integral/fractional rationals, ordinary integral floats and invalid domains. Patched results match all 1,752 expectations, versus 306 baseline matches. Repeated inputs are coverage cases, not independent software defects. The rational oracle never obtains its expected integer by first converting to float.
- The separate calendar scalar matrix has **63 cases** across the three fields: 63 patched domain matches versus 57 baseline. Final work and final stage outputs match exactly for both matrices. These are finite input-domain checks, not exhaustive fuzzing.
- Python AST and standalone/inline JavaScript syntax checks cover the staged release. A scoped AST check finds no direct non-test order_send call. This does not prove absence of dynamic execution, unrelated security issues or every possible failure.
- Nearby review traces include the broker normalizer's native feed and risk-plan callers, broker-spec availability failures, calendar coverage/time-window logic, generic sizing's existing guarded numeric adapter, lifecycle real-number handling, and prior health/portfolio validation fixes. No speculative edits are made to those unchanged modules.

## Compatibility and acceptance gates

Use a fresh extraction after backing up runtime databases, models, configuration and original research/calendar evidence. Do not merge over runtime data or silently rewrite rejected broker/calendar values into plausible authority. Preserve the invalid original and correct its verified source deliberately.

Recorded execution uses Linux Python 3.13.14 and the audit dependency set. No native Windows/MT5 session, live broker replay or real-money order was used. The SDK stub tests exercise application consumers, not a terminal deployment. Representative real broker candle/tick replay, environment-specific installation and sustained native Windows/MT5 shadow acceptance remain outstanding.

Keep enhancements paused until those deployment/broker gates complete. Live-server backtesting stays disabled and no live-order capability is enabled. These finite tests do not establish whole-application bug freedom, source authenticity, fill quality, investment performance or production security.
