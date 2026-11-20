# Deeper corrective audit — v2.5.82

## Outcome and scope

A bounded corrective release based on the exact delivered v2.5.81 ZIP, SHA-256 6c9f80616f853b90e57f68181dfc9e3ecfe567964cdec14c2f9d06dd1f1c960e. Its CRC, exact membership and all 496 payload hashes were verified before isolated extraction. The previous evidence ZIP was separately verified against its internal hashes before reusing frozen fixtures.

Production logic changes are confined to **mt5_feed.py and alerts.py**, plus build identity. The prior exact portfolio-risk arithmetic is unchanged. No dependency, model, strategy, risk limit, native SDK execution capability, lifecycle clock, database schema, stored financial history or migration policy is changed. This build remains signal-scanning and paper-trading research software, not a live-order release.

Acceptance: **3,007 tests pass on source, clean stage and fresh extraction of the exact final ZIP**, comprising 2,950 retained executed tests and 57 new methods. The exact new regression file on unpatched v2.5.81 has 21 nonpassing methods and 36 passing controls, with 60 failure entries and two errors because several methods contain subtests. This is not a claim of 21 independent defects. Retained fixtures/assertions/skip rules/tolerances are not relaxed; only three build-version expectations change. Final static inventories, diffs and release hashes are included in the evidence bundle.

## 1. Native quote validation could erase malformed types before settlement

The old native quote guard called float() after excluding booleans. NumPy complex values and zero-dimensional arrays could project into ordinary floats, including silently discarding an imaginary component. The downstream TradeChecker already rejected those original types, but only received the converted floats; its protection was bypassed by the upstream projection.

An end-to-end reproduction used the actual MT5Feed.get_tick and TradeChecker with a fake SDK and real temporary SQLite TradeLedger. A BUY opened at 100, stop 99, target 102 received malformed complex or array bid 103 and ask 103.2. The old pipeline exported the quote, recorded a WIN at 3R and changed the ledger. After correction, no quote is exported, the trade stays OPEN with unknown P&L, no settlement event is emitted and the complete ledger dump is unchanged. A malformed unused ask also invalidates a BUY quote. Valid BUY target/stop and SELL target controls still settle through the same real pipeline.

The feed now uses the existing broker_number native Real guard before conversion, preserving positivity, ordering and native timestamp checks. The same valid_broker_tick boundary protects both symbol resolution and packet export. An invalid selected symbol is not admitted on a projected complex quote; gold aliases may still resolve to a valid alternative, while non-gold symbols never fall back to gold. Disconnected feeds do not read the SDK. Precision, millisecond evidence and downstream age/opening-time controls are retained.

### Native contract compatibility

Numeric text and Decimal prices were previously accepted by the native feed's broad float conversion. They are intentionally rejected now, alongside complex, container, boolean, temporal, missing, nonfinite and unrepresentable values. Native int/float, NumPy real/integer and representable Fraction adapters remain supported. This is a native SDK boundary, not an instruction to loosen downstream risk validation or silently convert malformed broker data.

The separate TradeChecker input contract is unchanged: its retained numeric-text/Decimal quote and configuration controls still pass. Custom feed implementations are not certified by this change and must honor the data contracts themselves.

## 2. The adjacent native account path had the same bypass

Inspection found the identical float projection problem in balance, equity, margin, margin_free and profit. Fake-SDK probes reproduced all ten complex/array field combinations: the old feed exported every malformed account as ordinary financial values. Corrected code exports none of them.

The account reader first requires native Real values, then uses the existing finite_number scalar/range validator. The entire malformed account returns an empty packet rather than inventing an equity or financing sizing from a partial observation. Identity hashing is unchanged and no login/server secrets are written to this report.

The nonnegative broker price/spec validator is deliberately NOT applied to account financial states. Legitimate zero and negative balances/equity/profit/free margin must remain observable. Twelve signed/extreme/native-adapter account controls are exactly identical across baseline/work/stage. Existing scanner and risk checks still reject nonpositive equity for sizing; observing it is not approval to trade. Missing account/field and nonfinite/unrepresentable controls fail closed. Numeric text/Decimal financial fields intentionally cease to be accepted at the native SDK boundary.

## 3. Subnormal quote midpoints rounded at the intermediate difference

The old bid+(ask-bid)/2 avoids many overflows but can lose a half-subnormal difference or double-round. With bid equal to the smallest positive binary64 subnormal and ask twice that value, the midpoint should round ties-to-even to the ask; old code returned the bid.

get_tick now uses the existing exact-operand research_geometry.midpoint helper, without a new dependency or changed pricing model. Bid, ask, spread, UTC time, native milliseconds and symbol are not reinterpreted. Some final-bit midpoint values intentionally change. There is no rounding-to-cents, epsilon, clipping or strategy optimization.

An independent oracle uses Fraction on the actual binary64 operands, imports no production midpoint helper, and rounds the final exact midpoint once. All 1,024 seeded/full-range pairs match after correction, versus 986 before. The 38 changed packets differ only in midpoint and its oracle-match flag; other packet fields remain exactly identical. Endpoint equality, maximum finite values, subnormal ties and ordinary geometry are covered. This is binary floating evidence, not a new decimal-currency convention.

## 4. Alert cooldown type/range validation was incomplete

The old constructor accepted NumPy boolean, complex and zero-dimensional array settings through float conversion. It validated finite minutes but not the multiplied seconds; 1e308 finite minutes became an infinite cooldown. Huge integers also leaked OverflowError instead of the expected configuration ValueError; temporal values could leak TypeError.

The constructor now uses the existing finite_number validator and checks positivity and finiteness of converted seconds. Invalid scalar kinds and overflowing seconds raise ValueError before creating deduplication state. Valid text, Decimal, Fraction, NumPy real/integer, tiny positive and very large finite cooldown settings retain their behavior.

Nonconsuming can_alert, explicit register, exact-expiry cleanup, separate keys and atomic should_alert are unchanged. A 64-call/eight-thread same-key test consumes the cooldown exactly once. Nine frozen valid configuration/event schedules are identical across all three roots. Wall-clock changes cannot substitute for the existing monotonic timing; no sound, desktop notification or external alert is fired by this audit.

## Compatibility evidence and deeper adjacent review

All **2,041 prior frozen comparisons** are exactly identical across baseline, final work and clean stage: 144 detector, 79 execution, 245 calibration, 16 tick replay, 43 walk-forward, 180 timed artifact, 150 simulation, 832 calendar and 352 portfolio-risk cases. Per root, 2,040 are successful scenario outputs and one is the expected true simulation-range refusal. These are comparisons, not 2,041 successful executions. No numeric tolerance is applied. All frozen fixture/settings hashes are verified. Every portfolio case preserves its full temporary ledger dump; the v2.5.81 risk arithmetic is not changed or independently re-certified anew by matching outputs.

A separate **1,128 native/alert matrix** contains 1,024 midpoint pairs, 20 invalid quote inputs, 50 invalid account field inputs, 13 alert configurations, nine valid alert schedules and 12 signed account controls. There are 72 intentional changes: 38 midpoint corrections, eight quote rejections, 20 account rejections and six alert validation outcomes (four newly rejected inputs plus two normalized exception types). All other outputs are identical; final work and stage agree exactly on all 1,128. The matrix's alert text/Decimal settings remain valid even though native quote/account text/Decimal values do not.

Review also followed symbol resolution, broker milliseconds, checker freshness/opened-time checks, account profile binding/sizing gates, retained broker-spec validation, exact portfolio aggregation, worker draining/lease ownership and SQLite backup/migration call paths. Those neighboring paths are not changed speculatively. Retained suites cover many such contracts, but this is neither exhaustive control-flow exploration nor a claim that every deployment/runtime failure is solved. No performance or latency guarantee is inferred from synthetic tests; the existing exact midpoint helper adds arithmetic work on the native quote path.

## Package and evidence

Release membership is the original 496-payload whitelist plus this regression file and three release documents: **500 payloads, 501 ZIP members** including the self-excluded manifest. Runtime databases, logs, caches, credentials and generated audit probe files are not swept into the release. Static parsing covers 194 Python files and seven JavaScript scripts (two standalone, five inline). The direct order_send call inventory remains empty; that source check is not a production-security certificate.

The software ZIP is tested again after fresh extraction. Its CRC, exact member set, archive SHA-256 and all payload hashes in source/stage/extraction are rechecked after the extraction test run. All 496 baseline payload hashes are also rechecked; adding an unlisted new-test probe to the isolated baseline does not alter any baseline payload. Evidence includes probes, exact diffs, test logs, fixture hashes, replay outputs, independent oracle checks and archive checks. Historical release notes in the software describe earlier releases, not new certifications performed here.

## Before enhancements / deployment

Keep enhancements paused until authentic broker tick replay and native Windows/MT5 shadow acceptance have passed. This Linux audit uses a fake SDK and temporary synthetic paper state: it cannot demonstrate real broker fills, connection stability, terminal permissions, Windows notification behavior, profitability or whole-software bug freedom/security.

Back up the runtime directory and financial evidence. Extract the release into a fresh folder, install the declared requirements in an isolated environment and run `python -m unittest discover -s tests` from the application root. Do not overwrite a running installation or rewrite historical trades to match corrected results. Review custom broker/feed adapters for the stricter native Real contract before importing runtime data. Validate identity, quote age/spread/symbol/milliseconds, account observations, paper settlement and shutdown/recovery on the target terminal before any enhancement work resumes. No real account connection or live order was made during this pass.
