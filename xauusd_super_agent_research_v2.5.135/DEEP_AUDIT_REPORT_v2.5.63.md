# Pre-enhancement audit — v2.5.63

## Scope and evidence
This pass audits signal-filter regime and higher-timeframe calculations, then checks corresponding RSI and directional-movement formulas in pattern analysis, MA/RSI and the legacy backtester. It is not a whole-program bug-free or trading-readiness certification.

Baseline v2.5.62 ZIP SHA-256: `f7328ebb28948c41eefffab3637d76ea7d5038ea75d6bf1e6c62a307632f34bc`.
Baseline CRC, exact archive membership, all 414 manifest payloads and corresponding working baseline payloads were verified. Work was performed in an isolated copy.

## Reproduced findings
| Finding | Mechanism | Correction |
| --- | --- | --- |
| False bearish doji bias | Zero bullish bodies was interpreted as three bearish bodies; a flat fixture returned BEAR strength 10 | Require three strictly bearish bodies; dojis are neither side |
| RSI gains-only window labelled neutral | Zero loss became NaN, then fallback 50 | Explicit 100/0/50 zero cases and scaled arithmetic |
| Short/malformed regime metrics | Double-14 SMA ADX was evaluated before maturity; malformed OHLC could yield NaN metrics and a neutral classification | 28-bar regime boundary, owned OHLC validation and finite mature calculations |
| Scale-dependent DI/regime | Fixed price-denominator epsilons overwhelmed small-unit prices | Divide by true nonzero denominator; explicitly handle real zero range |
| Both directions survive a tie | Equal positive up/down outside-bar movements contributed to both DM series | Strict dominant positive movement; ties contribute to neither |
| Extreme swing points suppressed | High + low midpoint could overflow for valid large finite values | Equivalent low + width fractions |
| Inconsistent batch evidence | Caller mutation between bias and regime could change the evaluated history | Capture detached H1/H4 frames before both computations |

Related-formula review found the RSI zero-loss formula at three pattern call sites and the DM tie formula in pattern ADX and legacy backtest regime. These now share numerical primitives. Existing RSI interpretations (momentum versus mean reversion) are not made identical; caller smoothing policies are retained.

## Tests and verification
- 45 new existing-entrypoint regressions: baseline has 29 failures, 4 errors and 12 passes; patched implementation passes all 45. Invalid-input errors at the boundary are intentional compatibility changes, not 33 separately counted production bugs.
- 10 new primitive contract tests: RSI zeros/missing/huge values, negative/misaligned averages, strict DM dominance/ties, ADX warm-up, bool periods and input ownership.
- Full suite: 2,131 tests (2,076 retained + 55 new). Existing assertions and fixtures retained; prior test edits only update expected build identity.
- Python AST/compile: 171 files. JavaScript syntax: 2 standalone and 5 embedded bundles.
- Static non-test AST direct `order_send` calls: none found. This is a scoped static check, not proof against every possible dynamic execution path.
- See VALIDATION_REPORT_v2.5.63.txt for stage/archive verification and manifest counts.

## Remaining limits and gates
1. No native Windows/MT5, real broker, demo fills, rollover/DST/reconnect or long broker soak was tested in this Linux audit.
2. The new frame boundary validates index order/timezone, not timeframe cadence, gaps, closed-candle status, future cutoffs, broker/server identity or data-source ownership. It validates OHLC, not unused volume/spread columns.
3. Captured copies separate subsequent caller mutation, but are not atomic snapshots against mutation during copying and do not certify concurrency or hostile custom hooks.
4. Existing missing/short-H1 master fallback, 50-bar HTF eligibility and EMA200 seeding remain; this release does not establish a complete fail-closed missing-data policy or full indicator-history maturity policy.
5. Existing SMA-ADX approximation remains; MA/RSI retains its own Wilder EWM. Numerical corrections may alter signal/routing decisions; compare frozen old/new outputs and platform reference values using explicit smoothing definitions.
6. Legacy pattern warm-up display fallbacks and the pattern ADX silent exception handler remain. Unrelated indicators, historical data repairs, strategy claims and all other silent handlers are not certified by this pass.

Keep strategy enhancements paused pending frozen replay and intended-broker shadow evidence. Back up existing state, extract into a fresh folder and avoid multiple writers sharing the same writable data directory.
