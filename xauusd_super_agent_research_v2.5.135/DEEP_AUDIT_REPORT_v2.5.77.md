# Deeper corrective audit — v2.5.77

## Outcome and scope

This pass starts from the exact delivered v2.5.76 ZIP, SHA-256 769a8b76f607c043179f2a757931c74da4b2732d9147e0734a24d31b955c773a. The baseline CRC, exact membership and all 476 payload hashes were verified before isolated extraction. Prior audit evidence was hash/CRC-verified before reusing frozen fixtures.

The confirmed gap is **internal coherence of timed legacy backtest artifacts**. The only production logic change is backtest_artifact.py; the build identity is bumped separately. No enhancement, dependency, live-order capability, strategy tuning, fill-policy change or data/model migration is added.

Final acceptance: **2,787 tests passed** on source, clean staging and a fresh extraction of the exact final ZIP: 2,747 retained executed tests plus 40 new regression/control methods. The evidence bundle contains logs, exact before/after comparisons, the authoritative patch, fixture hashes and archive verification.

This bounded audit is not a whole-software bug-free, security, profitability or broker-execution certification.

## Reproduced defects

The producer declares source/decision/entry times, entry index, exit index, holding bars, fixed bracket levels, exit price, raw P&L and excursions. The prior validator checked scalar domains, outcome signs and source/decision/entry timestamp ordering, but not relationships among those execution fields.

On an actual synthetic engine-produced timed win, each of these independent mutations was accepted by validate_trade_record: exit_bar=0 before entry index 2; bars_held=999 instead of one; exit_price=0; pnl_r=42 instead of two; rr=999 instead of two. Further regressions reproduce contradictory losses, signed expiry marks, expired exits at an allegedly unhit stop/target and excursions smaller than the exit movement.

This was not only an offline metadata issue. analyze_results could aggregate a fabricated but sign-correct P&L. A retained tail of 100 records from 101 total records skipped complete-tail recomputation by design; a positive tail P&L inconsistent with its own fill could therefore pass. Saved/memory HTTP results could be returned ready despite contradictory timed execution fields. Full source OHLC is not needed to detect those particular internal contradictions.

## Corrections

When either timing field is declared, the existing paired timestamp check is retained and a shared timed-execution coherence check now enforces:

1. At least one observed holding bar and exit_bar = bar_index + bars_held - 1. In this producer bar_index is the **entry** index i; the source candle is i-1. No invented exit timestamp or assumption of gap-free wall-clock time is added.
2. Positive exit price. Winning exits equal take_profit, losing exits equal stop_loss; an expired close mark lies strictly inside the unhit bracket. These are existing legacy _simulate rules, not new broker-fill assumptions.
3. pnl_r equals (exit_price-entry) times direction divided by initial stop risk. It is a raw measured field, not a rounded display value. rr retains the producer's distinct one-decimal Pattern.rr contract. Even a tiny positive win with displayed rr=0 remains valid when its raw P&L is representable.
4. max_favorable/max_adverse cover the signed movement from entry to exit, in absolute price units as recorded by the producer. These are only necessary lower bounds; the validator does not reconstruct the full intrabar path or prove reported excursions are authentic.

The check runs before analyzer aggregation and on every retained trade row, including partial tails where complete aggregate recomputation is unavailable. Existing runner publication and HTTP saved/memory result paths already share that validator, so no duplicated endpoint policy is needed. Contradictions fail with ValueError/unready HTTP 422. Invalid memory does not silently fall back to a valid saved artifact. No source file, caller payload, historical artifact or ledger is rewritten by rejection.

## Compatibility and explicit limits

Untimed historical rows keep their existing compatibility path, including placeholder execution fields. The patch does not pretend missing historical timing is observed, require a migration or infer source candles. Such rows remain less corroborated. Removing timing metadata selects that legacy path; this is not a cryptographic authenticity or tamper-proof format. A fully fabricated but self-consistent record can still pass these mathematical checks. Configuration hashes are not signatures.

The fixed-bracket contract belongs to the legacy backtest artifact schema. It does not apply the same assumptions to EventBacktester spread/slippage, ticks or real broker fills. No execution formula, conservative same-bar ordering, signal chronology, censoring classification, strategy formula or display precision was changed.

The numerical peer check also retained an explicitly tested geometry behavior: price_std of two adjacent minimum subnormal prices may correctly round to zero. It was not relabeled a bug merely because outcome-statistics helpers deliberately reject some nonzero underflows. No blanket geometry underflow policy was changed.

## Regression and replay evidence

- The final 40-method regression file has **26 unique nonpassing methods and 14 passing controls** on v2.5.76. Its 40 failure entries include repeated subtests; these are not 40 distinct production bugs. The exact same file passes after correction.
- Tests cover both directions, wins/losses/expired marks, holding counts, positive exit prices, raw P&L versus rounded R:R, excursion coverage, accepted/rejected caller immutability, historical untimed compatibility, partial retained tails, saved-file non-rewrite and memory/disk HTTP behavior.
- All prior test files are byte-identical except three build-version expectations. Static inventories preserve retained methods/assertions, with no removed fixture, skipped retained test or relaxed tolerance.
- All **527 prior frozen replay cases** succeed and have identical normalized outputs: 245 calibration, 144 detector, 79 event, 16 tick and 43 walk-forward cases.
- **180 additional valid timed-artifact cases** exercise the actual legacy engine, analyzer and artifact reader: six intraday timeframes (M1 through H4), BUY/SELL, target/stop, flat and positive/negative expiry marks, and 1/2/4-bar horizons. Closed-form expected P&L (2R, -1R or a declared quarter-R mark) and index/holding identities are asserted independently of validator output. All cases succeed and remain identical before/after. Their synthetic repeated fixtures are compatibility controls, not independent strategy observations or performance evidence.
- Artifact normalization removes only generation timestamps and the intentional provenance build-version difference. Configuration/hash, runtime, raw trades, summaries and all numeric fields remain in the exact comparison. No broad floating tolerance is used. Total replay comparison scope is **707 successful identical cases per version**.
- Clean-stage replays equal reviewed patched outputs exactly. Fixture/scenario hashes, source settings, raw outputs and strict review scripts are bundled. The no-argument replay.py fixture-generation mode is not used.
- Final source/clean-stage/exact-ZIP suites, Python AST, standalone/inline JS syntax, scoped direct order_send search, ZIP CRC/member equality and all post-test payload hashes are delivery gates. Scoped call searches are not dynamic execution or security proofs.

## Handoff and outstanding gates

Back up runtime databases, models and research evidence, then use a fresh extraction. Preserve old artifact/source identities. Regenerate affected reports from their preserved inputs deliberately; do not edit failed records into apparent readiness. Contradictory timed records that were accepted previously will now be rejected.

Representative real broker candle/tick replay, deployment dependency compatibility and native Windows/MT5 shadow validation remain open. The synthetic tests do not establish broker fill quality, source-data authenticity, external feature chronology, complete historical reconstruction or absence of every remaining bug. Keep enhancement work paused until those acceptance gates are complete.
