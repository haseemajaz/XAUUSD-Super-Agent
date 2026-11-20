# Deeper corrective audit — v2.5.71

## Outcome and acceptance

This pass follows the 32 remaining span-based EWM locations inventoried in v2.5.70, then inspects adjacent volume arithmetic and shared-helper edge cases. It fixes reproducible defects rather than adding enhancements. Release acceptance is **2,514 passing tests: 2,471 retained plus 43 new regression/control methods**, with full source, clean-stage and exact-final-ZIP runs and post-test payload-hash verification.

This remains a Linux research-build audit, not a guarantee that all software bugs have been found, a security certification, proof of profitability, or permission for live trading.

## Findings, evidence and changes

### Remaining peer EMA drift produced false directional evidence

The previous release corrected EMA arithmetic only in selected engines. Seven production modules still contained 31 positive-price pandas span-EWM calculations: backtest.py (3), gold_intelligence.py (2), market_context.py (2), opportunity_radar.py (1), patterns.py (18), playbook_strategies.py (3), and trade_radar.py (2). The separate MACD signal calculation was a 32nd, signed, site.

A 60-bar one-ULP down-step near 8027.875534209195 is sufficient to reproduce a concrete public-output error: Gold Intelligence reported -100 technical direction even though its two stable EMAs remain equal. Trade Radar also produced an EMA20 trend-pullback candidate from the spurious EMA20/50 ordering. New direct tests exercise those outputs, not just helper implementation details.

All 31 positive-price sites now reuse indicator_math.ema_series. Coverage tests call all 12 affected enclosing functions; a static inventory checks that no direct span-based EWM call remains. Periods, first-observation seeding, formulas, confidence weights and strategy thresholds are not retuned. At floating-point boundaries, corrected values and resulting evidence can intentionally differ.

### Signed MACD requires a different input contract

MACD differences may be zero or negative, so blindly replacing its signal EMA with a strictly positive price helper would create a new regression. Added signed_ema_series with the same first-seeded delta recurrence and finite real scalar validation, but allowing signed and zero inputs. The price helper retains its positive-only contract.

For opposing values such as +1e308 and -1e308, the difference overflows binary64 although the span-3 midpoint is representable and equals zero. A local Decimal fallback computes the convex combination when the subtraction overflows. Ordinary finite differences keep the existing delta arithmetic. Tests cover signed seeds, zero, extreme transitions, invalid scalars/spans, index/name ownership and a separate ordinary delta-recurrence reference. Alpha/Wilder RSI EWM calls are not span-based price EMAs and are deliberately untouched.

### The shared span-1 price EMA was not always the identity

For values [1e308, 1] and span=1, previous + (current - previous) rounded to zero, so the prior helper rejected valid input. Span=1 now returns an owned, validated copy directly. The identity is also covered at the largest finite float followed by the smallest positive subnormal and with signed oscillator values. Validation still precedes the identity shortcut, so booleans, nonfinite values and nonpositive price inputs are not bypassed.

### Triple Confluence crashed with a zero volume baseline

An otherwise valid bullish or bearish ten-bar confluence window with zero volume in the earlier five bars and positive recent volume passed the volume-expansion comparison, then divided by zero while formatting its name/notes. Both directions reproduced ZeroDivisionError.

The rule now validates its ten consumed volume scalars as finite nonnegative real values, computes finite means, and explicitly treats a zero baseline as insufficient ratio evidence: no setup is emitted until a positive baseline exists. It does not fabricate a percentage, add an epsilon, backfill volume, or promote the setup on a newly invented threshold. All-zero and ordinary nonexpanding windows remain no-setup cases. Invalid consumed volume now raises ValueError. Unconsumed older volume rows are outside this local check; this is not new whole-frame validation or broker-volume attestation.

### Extreme finite ratios crashed formatting; large sums suppressed expansion

A baseline of 1e-308 followed by recent volume of 1e308 made the float ratio infinite; int(infinity) raised OverflowError in both directions. A separate ordinary 2x expansion using five volumes of 5e307 followed by five volumes of 1e308 overflowed np.mean's sum and lost otherwise valid expansion evidence.

The rule now uses finite_mean for its five-bar windows, then Decimal arithmetic for the ratio and integer percentage text. The true ratio/percentage is not forced through binary64; extreme names can contain large percentage integers. Strict expansion >1.05 and strong-volume bonus >1.3 retain their intended values. Exact and just-above boundary controls verify both thresholds. Correcting arithmetic can affect prior roundoff-boundary behavior; no broader strategy equivalence is asserted.

## Regression evidence and retained tests

The initial 39-method baseline reproduction produced 37 failure entries and 6 error entries because subtests can produce multiple entries per method. There were **33 unique nonpassing methods**, not 43 independent software bugs. Six methods were passing controls. Four additional strict-threshold controls bring the final regression suite to 43 methods.

Only three retained files change expected build version: test_demo_report.py, test_analysis_export.py and test_v23_hardening.py. The earlier independent MA/RSI reference tests are retained byte-for-byte. No retained test method, assertion, fixture or tolerance is removed or weakened. Coverage includes numerical checks, real false-direction/candidate outputs, call routing and static inventory; routing checks alone are not treated as proof of mathematical correctness.

Existing tracker crash/recovery, receipt/hash-chain, malformed-input and process/concurrency tests remain in the full suite. No tracker production file is changed by this release. Existing microsecond precision, schema 3, corrupt-state rejection and upgrade caveats remain in force. This pass introduces no automatic state migration, historical repair, deletion or rekeying.

## Expanded frozen replay

Reused the six SHA-256-frozen 240-bar fixtures from earlier audits: ordinary trend, ordinary choppy, three-decimal prices, flat, tiny-scaled and huge flat. Replayed the previous nine paths plus all 12 newly affected enclosing functions: **126 baseline and 126 corrected cases**.

Both versions completed all 126 cases with finite normalized serialized output. Normalization converts dataclasses, enums and timestamps for comparison and omits generated_utc timestamps; it does not accept nonfinite numeric outputs. Only ten numeric output leaves changed. No strings, labels, list lengths, candidate/signal identities, directions, scores or confidence values changed on these fixtures. Changes were raw advisory stop/target2 or playbook key-level arithmetic, with maximum absolute difference recorded in replay_review.json. The targeted one-ULP and volume-fault tests intentionally cover changes not present in these ordinary replay cases.

The original nine replay paths were unchanged. Frozen synthetic comparison is not actual broker replay or fill validation, exhaustive strategy equivalence, quote provenance, candle finality or profitability evidence. The retained legacy engine may still have unrelated numerical/validation assumptions; no claim is made that replacing its EMAs hardens its entire input/output surface.

## Integrity, operation and remaining gates

Baseline v2.5.70 ZIP SHA-256: 96d62105a3b786d00381ae82e857817c7e3c9d4efa8336af89442fea89eef15b. Its CRC and all 452 payload hashes were verified before isolated extraction. The new release has 456 manifest-listed payloads and 457 archive members including its self-excluded manifest. The checksum companion identifies the exact ZIP; test logs, source diff, original reproduction, replacement/static inventories and frozen replay are in the separate evidence bundle.

Python/JavaScript syntax checks and a direct non-test order_send AST inventory are performed. Zero direct calls is a limited static finding, not proof against every dynamic code path. No live-order execution, new dependency, feature or optimization is added.

Back up runtime state and audit files, stop the application and use a fresh extraction rather than overlaying a running installation. Recompute research outputs and compare with frozen actual broker data before adopting changed calculations. Do not delete rejected history merely to make startup pass.

Further enhancements should remain paused until the intended environment supplies actual broker candle/volume replay and native Windows/MT5 shadow evidence, including symbol/calendar conventions, reconnect/stale-feed behavior and platform locking. Those checks were not performed here and cannot be completed by Linux unit tests alone.
