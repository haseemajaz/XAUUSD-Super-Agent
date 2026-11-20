# Deeper corrective audit — v2.5.73

## Outcome and scope

This bounded audit continues from verified v2.5.72, examining event replay, plan admission, time-of-exit excursion accounting and adjacent lifecycle/tick boundaries. The v2.5.72 ZIP checksum, CRC, exact member set and all 460 payload hashes were verified before creating an isolated repair copy.

Final acceptance: **2,620 tests passed: 2,563 retained plus 57 new regression/control methods.** Acceptance requires the source, clean staging tree and exact final ZIP extraction to pass the complete suite, plus post-test payload verification. The accompanying evidence bundle records these gates and the exact release checksum.

No enhancement, live-order capability, strategy optimization, dependency, tracker-history rewrite or database migration was introduced. This is not a whole-software bug-free, security, profitability or broker-execution certification.

## Reproduced findings and corrections

### 1. Invalid source plans could become apparently valid replay trades

EventBacktester selected BUY/SELL candidates using signal/confidence but did not validate source stop/entry/target ordering first. Its rebased mode took absolute risk/reward distances. A BUY with entry 100, stop 101 and target 99 consequently became a new valid-looking BUY around the next open. SELL had the symmetric defect. Invalid high-confidence rows could suppress valid runner-up candidates or reach calibration. NaN/out-of-range confidence and malformed arithmetic scalars were not consistently rejected.

Selection now deep-copies and normalizes the consumed price/confidence fields, checks finite positive prices, confidence in [0,100], side-correct ordering and finite source R:R **before** calibration or ranking. Invalid candidates are skipped; valid runners-up remain eligible. Numeric text/Decimal inputs remain supported. Dataclass replacement and namedtuple replacement preserve immutable adapters; ordinary mutable Pattern/namespace adapters are copied. This is a trusted callback interface, not a sandbox for malicious Python plugins.

### 2. Callback code could rewrite the replay's execution evidence

Validation inspected the caller frame but run() continued using it. A signal callback retaining a reference to that frame could change the next bar's open after validation and change the replay fill. It also received a slice rather than an explicitly owned callback history. Numeric-text OHLC validation used a converted temporary while callbacks still saw strings.

Replay now captures a normalized owned OHLC frame before callbacks, including an owned index; each decision receives its own history and index. Real scalar OHLC, unique columns, chronological unique timezone-aware timestamps without NaT, positive prices and valid bar geometry are enforced. Mutation through the caller reference no longer changes the captured execution data, and history edits do not persist into subsequent decisions. This does not prove source-data authenticity, finality, timeframe cadence, point-in-time indicators or safe arbitrary concurrent Python execution. Extra object-valued metadata is not a general deep-copy/security boundary.

### 3. Configuration could pass validation but fail or mean something else later

Numeric text passed float-based checks but the unnormalized original configuration was used in arithmetic. An integral float warmup could pass an integer-equivalence check and later fail in range(). Truthy strings could activate boolean flags. Invalid selection/calibration modes could remain dormant when there were no candidates, and decision-bound int() conversion silently truncated fractions or admitted booleans.

BacktestConfig is now validated eagerly at EventBacktester construction and replaced with normalized arithmetic operands. Discrete parameters/bounds require genuine integral scalars, flags require native booleans, and every mode is checked independently of candidate availability. Arithmetic strings/Decimal remain supported. These are intentional stricter API boundaries: warmup_bars=1.0 and signal_start=True are rejected rather than coerced; invalid configuration may raise earlier than before. Missing configured spread-column fallback remains unchanged. Present per-bar spreads use real-scalar validation when consumed.

### 4. Gap exits incorporated prices observed after the trade was closed

The OHLC simulator updated MFE/MAE from the whole bar before checking its opening gap. A trade closed at that open could inherit an extreme high or low reached afterward. Four explicit BUY/SELL stop-gap and target-gap probes reproduce the error.

Opening quotes are now incorporated first. If the open triggers an exit, replay stops before consuming that bar's high/low. Otherwise the prior full-bar excursion convention and conservative/optimistic/skip same-bar policy remain. In the gap controls, fills, exit reason and P&L are unchanged; only MFE/MAE are corrected. **Non-gap OHLC excursions remain bar-based bounds, not tick-accurate extrema before exit**: OHLC alone cannot reconstruct intrabar ordering. No new intrabar ordering assumption was added.

### 5. Stored evidence lost prices and small returns; recoverable arithmetic failed

EventTrade rounded prices to eight decimal places and outcomes/excursions to six. A valid tiny-scale trade could store entry/stop/target as zero, adjacent representable price levels could collapse, and a positive small cash result could become zero. Intermediate gross_price * contract_size could overflow even when the final product after lot_size was finite. A tiny cash-risk denominator could underflow before R division.

EventTrade now retains measured binary64 values without display rounding. Compensated fill summation avoids unnecessary chained-addition loss. Cash and R use exact float-operand Decimal arithmetic with a local high-precision context; conversion occurs after the scaled products and ratio. Truly unrepresentable cash/R, nonzero cash/R that underflows to zero, nonfinite excursion ratios and nonpositive/nonfinite executable exit prices fail explicitly with ValueError. There is no epsilon, clipping, fake zero return or substitute fill. Regression probes cover tiny/adjacent prices, small positive returns, recoverable intermediate overflow/underflow and explicit rejection of unrepresentable results.

Reports/UI retain their separate display formatting. Raw artifact consumers should no longer expect eight/six-place rounding in EventTrade fields; this is an intentional evidence-precision correction. Existing historical artifacts are not rewritten. Replay them from original source data where these corrections matter.

### 6. Related lifecycle and quote adapters had inconsistent scalar validation

Lifecycle float() coercion admitted booleans, complex NumPy scalars and zero-dimensional arrays. A list-valued timeframe could raise TypeError instead of returning INVALID. A finite positive price plan could produce Infinity live R:R and be accepted. Tick-replay stop/target/slippage, event per-bar spreads and paper-checker quotes/configuration had related scalar gaps even where their adjacent input validators were stricter.

Those consumed operands now use the existing shared real_number adapter, retaining numeric text/Decimal while rejecting booleans, complex, temporal and container/array inputs. Lifecycle returns INVALID for malformed timeframe/price/threshold inputs and nonfinite derived ratios. Paper-checker bad quotes are rejected before ledger access; existing ledger integration/atomicity tests are retained. No paper-checker expiry, target marking, symbol matching, management milestone or live-order policy changed. Existing neutral/context lifecycle behavior remains unchanged.

## Validation and independent comparisons

- The final **55-method baseline reproduction** had 43 unique nonpassing methods and 12 passing controls. Its 71 failure entries and five error entries include multiple subtest failures; they are not 76 distinct production bugs. The final suite adds two immutable-adapter ownership controls, for 57 new methods total.
- All prior tests are retained, with only three build-identity expectations updated. Byte comparisons and AST method/assertion inventories are included in evidence; no prior tolerance, fixture, method or assertion was removed or relaxed.
- A development-stage immutable-adapter regression introduced by field assignment on copied frozen/tuple objects was caught by the additional controls and corrected with replacement semantics. Intermediate failures are retained in evidence, not hidden.
- Frozen synthetic detector replay: **six fixtures x 24 paths = 144 cases**, all successful, finite normalized numeric output and identical baseline/patched detector results.
- Synthetic execution replay: **79 cases**, successful on both versions. Across 72 ordinary cases (three histories x two sides x two entry modes x three same-bar policies x two cost settings), trade counts/timestamps/sides/reasons are unchanged. Numeric differences fit prior storage-rounding precision plus floating arithmetic. Four gap cases change only excursions; two invalid-plan cases change one admitted trade to none; one caller-mutation case now uses captured source evidence instead of mutated execution bars.
- These fixtures are synthetic regression controls, not broker-volume, tick-liquidity or strategy-performance evidence. Baseline and final normalized outputs, review assertions and frozen fixture hashes are supplied.
- Python AST, standalone/inline JavaScript syntax, scoped direct order_send-call search, exact archive member/hash/CRC checks and post-extraction full-suite results are recorded separately. A scoped static search cannot prove absence of dynamically constructed broker calls or security vulnerabilities.

## Safe handoff and remaining gates

Back up the runtime database, journal, calibration and research evidence; use a fresh extraction, not an in-place overwrite. Do not silently combine new full-precision event results with old rounded results as identical evidence. No persisted ledger repair or automatic history migration is performed.

Keep enhancements paused until representative real broker candle/tick data and native Windows/MT5 shadow checks validate expected symbol/lot precision, spread/cost settings, timezone/close timing, gaps and data-end censoring. Those environments and real broker data were not available here. Intrabar OHLC ambiguity, source provenance and market-model assumptions remain explicit limitations. The passing suite establishes the tested correction boundaries, not absence of every possible bug.
