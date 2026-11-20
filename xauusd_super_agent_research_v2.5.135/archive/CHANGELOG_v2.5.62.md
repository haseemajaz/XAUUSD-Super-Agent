# v2.5.62 — Explicit regime routing and stable owned batches

## Corrected
- Unknown, missing, null, misspelled or malformed regime names no longer bypass family rules or silently inherit NEUTRAL. A supported regime must be supplied explicitly, including for empty batches.
- Routing metadata validates known pattern categories, nonempty text names and grades A/B/C/D/X. Missing grade retains the established C default.
- Supplied candidate timeframes must be supported and match their batch group. Unsupported groups and malformed containers fail explicitly.
- A batch captures one regime name and copies its context; each evaluation receives an isolated context copy. All candidate metadata is prepared before policy evaluation.
- Routed standard candidates are deep-copied, preventing later caller mutations of names, category objects, levels or nested context from changing emitted evidence.
- Configured range-blocking phrases now match ordinary whitespace/case variation, including EMA tab stack and trendline newline break. Phrase lists and valid family rules are unchanged.
- Public evaluate overrides remain supported for valid inputs. Custom decision permissions must be real booleans with nonempty text reasons; truthy text such as 'False' cannot authorize a route.

## Compatibility and boundaries
Malformed contracts raise ValueError; legitimate policy blocks still return RouteDecision(False, reason). Explicit NEUTRAL remains permissive under the existing family policy. Family routing is not full confidence, geometry, freshness, symbol/account or trade-admission qualification. Lightweight ptype.value/name/grade objects remain supported; missing timeframe declarations are not attested.

Output objects are now copies, not the original caller identities. Copyability and valid context/decision contracts are required for batch routing. Custom policies remain trusted extensions, not independently verified risk controls. No strategy, scoring weight, session, sizing, execution or schema expansion was added.

## Verification
53 new regression methods, including the 65-case known-family/regime matrix. Against verified v2.5.61: 30 failures, 8 errors and 15 passes; not independent bug counts. Patched source suite: 2,076 passed, no skips, including all 2,023 existing methods. Existing assertions/fixtures are retained; only current build-version expectations changed. Full packaging evidence appears in the validation report.
