# Deeper corrective audit — v2.5.83

## Outcome and scope

Continues from the exact delivered v2.5.82 ZIP, SHA-256 **a5a3f2bd71e47bae98edf404983e99fc9eeb5b8d80d83c2d84a67ce9c7330d63**. All 500 baseline payload hashes, ZIP CRC and exact 501-member set were verified before isolated extraction. Prior audit evidence was separately verified against its internal hash manifest before frozen fixtures were reused.

Production logic changes are limited to **scanner.py, database.py and live_publication.py**, plus build identity. This pass follows v2.5.82's native feed corrections through runtime identity binding, historical evidence persistence and completed web publication. It does not change strategies, risk settings, pricing models, tolerances, dependencies, schemas, clocks, execution capability or saved financial history. No real account was connected, live order placed or external alert fired.

Final acceptance: **3,046 tests passed** on source, clean stage and a fresh extraction of the exact final software ZIP: 3,007 retained executed tests plus 39 new regression/control methods. All retained tests are byte-identical except three build-version expectations; assertion/fixture/tolerance/skip rules are not weakened. Static inventories and exact diffs are in the evidence. This is a bounded corrective audit, not universal bug-free, security, broker-fill, target-platform or profitability certification.

## 1. Scanner equity projection could establish durable account authority

Although v2.5.82 protected native SDK account values, the scanner's independent account gate still excluded only Python bool before float(raw_equity). A supplied NumPy complex scalar, zero-dimensional array or NumPy boolean could become a valid real equity before the RiskManager saw the original type. This gate is also used with injected/custom feed observations, so relying on the native SDK boundary alone was insufficient.

Reproductions used the actual scanner method (AST-loaded by an unchanged retained fixture), a real temporary TradeLedger and RiskManager. Each of those three malformed scalar kinds was accepted on the baseline, changed the full ledger dump by binding an account profile and created a daily-risk anchor. Huge integer input instead leaked OverflowError without changing state. The patched method rejects each input with ValueError before any profile or risk-anchor mutation.

The scanner now applies the existing finite_number validator before float projection and durable profile binding. Existing numeric text, Decimal, Fraction and NumPy real/integer adapters remain supported at this scanner boundary. This does not loosen v2.5.82's deliberately stricter native SDK contract. Freshness/identity/account-switch and missing-owned-anchor rules remain intact. New tests also verify invalid inputs leave an existing profile and risk file unchanged. The change is prevalidation, not a cross-file atomic transaction redesign or automatic repair of an already-bound malformed historical profile.

## 2. History APIs could persist projected complex/container evidence

The history database's shared _finite_number validator likewise called float() after a boolean check. NumPy complex and zero-dimensional array values could be converted into prices, setup levels, confidence, reported R, resolution P&L or excursions. Unlike a harmless display cast, those conversions could become durable financial observations. Large integers leaked OverflowError rather than the API's expected ValueError validation boundary.

A baseline probe called real database.save_tick with temporary SQLite state: complex and array price values were accepted, inserted rows and changed the complete database dump. After correction, each is rejected and the dump remains byte-for-byte equivalent as SQLite SQL text. New tests extend this to all tick sides, setup financial fields, all-signal storage, resolution fields and query/dedup scalar arguments. In particular, malformed complex/array exit or P&L inputs cannot close a pending setup; the entire database dump stays unchanged.

The shared validator now delegates to the already-established finite_number scalar/range guard. Normal numeric text, Decimal, Fraction, native numbers and NumPy real/integer inputs remain supported. Missing, boolean, complex, container, temporal, nonfinite and unrepresentable values are rejected before being projected or persisted. This preserves caller adapter compatibility while closing type-erasure gaps; it does not add a new dependency or change the schema.

Valid WIN/LOSS direction/geometry/return consistency, observation chronology, profile ownership checks, writer transactions and dedup rules are unchanged. Receipt-only history may still omit executable sides as documented and must not be promoted into broker-observed evidence. Existing corrupt/projected historical records are not guessed at or rewritten automatically.

## 3. Correct native midpoints still failed downstream consistency checks

v2.5.82 corrected MT5Feed.get_tick midpoint arithmetic. However, live_publication.safe_live_view and database.save_tick's broker-observed branch still checked price against (bid+ask)/2. With finite bid 1e308 and ask 1.7e308, their sum overflows even though the correct midpoint 1.35e308 is finite. A valid native quote could therefore be rejected as contradictory by both downstream consumers.

Both checks now use the existing exact-operand midpoint helper. No new formula, dependency, rounding-to-cents, epsilon, clipping or geometry tolerance is introduced. Existing math.isclose tolerances are retained; this is not a tightening of approximate quote-consistency policy. Bid, ask, spread, symbol and broker timestamp evidence are not reinterpreted.

The integration regression passes the actual fake-SDK MT5Feed packet through actual history storage and the publication validator. Large valid quotes now persist as broker_observed evidence and become ready research publications. Same-observation idempotency returns no duplicate insert and leaves the dump unchanged. Wrong large midpoints, crossed/missing sides, stale quotes and conflicting same-time quotes remain rejected. The server's real extracted publication function also accepts valid large cycles and still maintains its state/chart lock and prevalidation behavior.

An independent Fraction oracle rounds the exact native binary64 midpoint once for 512 deterministic endpoint pairs: 32 deliberately large finite pairs, 32 adjacent-subnormal pairs and 448 seeded full-range pairs. For every corrected work/stage case, live publication is ready and temporary history stores exactly the oracle midpoint, bid, ask and broker_observed basis. All 512 pass both consumers after correction; baseline rejected the 32 large pairs in both. These are synthetic floating range checks, not claims that such extreme prices are real gold-market observations or broker-fill evidence.

## 4. Falsy invalid live account shapes bypassed the mapping check

The publication guard used raw.get('account') or {}, so explicit [], False, 0 and empty text became a temporary empty mapping for validation. The original malformed values could still be copied into a ready view. All four baseline probes were marked ready despite violating the intended account mapping check.

The fallback now applies only when account is None. Explicit nonmapping values fail closed, clear decisions/quote/account authority in the returned safe view, and do not mutate the raw publication. Missing account, explicit None and empty mappings retain their existing optional-context behavior. Validated top-level identity, symbol, scan count and freshness checks are still required; this shape correction does not make account context mandatory or certify equity/solvency. A mismatched account identity remains blocked.

An integration test calls the server's actual publication function with a falsy malformed account. It rejects the cycle before either shared state or chart store changes. Ready publications still explicitly disable execution. This is not a change to authentication, terminal access or live execution permissions.

## Tests, compatibility and provenance

- The exact final new regression file on baseline v2.5.82 runs 39 methods: **22 nonpassing methods and 17 passing controls**, with 27 failure entries and 12 errors because methods include subtests and the old code raises other exception types. These are method counts, not 22 independent defects.
- The first targeted run accidentally exposed an imported retained TestCase class to unittest discovery: it ran 38 local methods plus 15 imported retained methods, all passing. The fixture is now imported as a module, avoiding duplicate discovery; an additional feed/history integration method brings the exact final new-file total to 39. No retained test or production policy was changed to make tests pass. Both logs are retained as harness provenance.
- All **3,169 prior frozen comparisons** are identical across baseline/final work/clean stage: 144 detector, 79 execution, 245 calibration, 16 tick, 43 walk-forward, 180 timed artifact, 150 simulation, 832 calendar, 352 portfolio and 1,128 native quote/account/alert cases. The first nine families have 2,040 successful scenario outputs plus one expected simulation-range refusal. The 1,128 native cases intentionally include validation refusals and exception results; they are not 1,128 successful operations. No numeric tolerance is used for replay equality. Frozen fixture/settings hashes are verified.
- The prior native midpoint oracle remains 1,024/1,024 matches. Portfolio ledger dumps remain unchanged. These are regression compatibility checks, not a new independent financial-risk oracle certification.
- The new **548 downstream boundary scenarios** include 512 midpoint/persistence pairs, 14 scanner equity cases, 14 history scalar cases and eight account shapes. Patched work/stage match exactly; 503 baseline outputs are unchanged and 45 intentionally change: 32 midpoint acceptances, six scanner outcomes, three history scalar outcomes and four account-shape refusals. Scanner changes comprise three newly refused projected scalars and three normalized exception types (huge integer, temporal and missing input). History changes comprise two newly refused projected scalars and a normalized huge-integer exception.
- For cross-root boundary comparisons, only actual profile creation UTC fields and risk-anchor wall-clock day/updated time are omitted. Financial/identity/acceptance fields remain exact. Full raw ledger/database dumps and existing risk-file bytes are separately checked within the invalid-input tests; production chronology/freshness policy is not relaxed. All replay JSON uses allow_nan=False and no string fallback for unsupported values. Synthetic samples have explicitly fixed publication epochs; actual temporary broker-history writes use fresh timestamps.

## Adjacent review, release packaging and limits

The review traced native feed validation, scanner binding order, RiskManager's independent finite guard, database setup/resolution validation, quote observation freshness, completed-cycle publication and server state/chart prevalidation. Shared scalar and midpoint helpers were reused rather than adding speculative coercion or arithmetic variants. Risk sizing/daily-loss formulas, portfolio limits, lifecycle resolution models, worker ownership and SQLite migration rules remain outside this patch and retain their tests. No claim is made that every branch, custom adapter or operational failure has been exhaustively checked.

Static parsing covers **195 Python files and seven JavaScript scripts** (two standalone and five inline); the direct order_send call inventory remains empty. Syntax and call inventories are not security proofs. The exact midpoint helper adds arithmetic work; no throughput or latency guarantee is inferred.

Release membership is the original **500 payload whitelist plus four explicit additions**, for 504 hashed payloads and 505 ZIP members including the self-excluded manifest. Runtime databases, logs, caches, credentials, temporary probes and generated audit outputs are excluded. After fresh extraction tests, all work/stage/extraction payload hashes, all 500 baseline payload hashes, ZIP CRC, exact membership and archive SHA-256 are rechecked. Evidence includes the exact patch, inventory, probes, regression logs, frozen fixture hashes, replay outputs, oracle/state checks and final archive verification. Historical release notes describe earlier passes, not new work re-performed here.

## Before enhancements

Enhancements remain paused pending authentic broker tick replay and native Windows/MT5 shadow acceptance. This Linux fake-SDK/temporary-state audit cannot establish real connection stability, broker permissions/fills, Windows notifications, profitability, universal bug freedom or production security.

Back up runtime state and stored financial evidence, then extract into a fresh directory. Install declared requirements in an isolated environment and run `python -m unittest discover -s tests` from the application root. Do not overwrite a running installation. Review custom feed adapters, validate identity/quote age/symbol/spread/milliseconds and paper settlements on the target terminal, and exercise shutdown/recovery. Do not silently rewrite old financial outcomes or risk anchors to match new validation. Any previously stored projected or malformed evidence requires explicit, evidence-preserving review rather than a guessed automatic migration.
