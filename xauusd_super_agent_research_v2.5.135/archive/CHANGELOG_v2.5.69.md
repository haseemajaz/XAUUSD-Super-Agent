# v2.5.69 — Precision and tracker publication-boundary corrections

- Correct population standard deviation near float resolution: compute the mean/centered variance using exact float operands and convert only the result. Fixes a v2.5.68 helper regression.
- Correct midpoint nearest-even rounding for subnormal endpoints with an exact-operand mean.
- Use measured normalized position for HTF 65%/35% tests instead of rounded price-threshold addition.
- Use a stable, first-observation-seeded adjust=False EMA recurrence in signal-filter regime/HTF calculations. Prevent impossible constant-history drift outside observed prices; keep spans and thresholds unchanged.
- Validate/normalize all consumed incoming tracker fields before publishing previous pending events. Invalid/duplicate/future packets cannot drain the pending queue or mutate state/mirror/audit evidence.
- Require an explicit fair_value_gaps list on an observed tracker timeframe. Missing evidence no longer counts as an observed empty list that can expire zones.
- Normalize finite real scalar zone geometry, optional numeric metrics and aware UTC formation times before serialization; reject invalid types/bounds with ValueError.
- Make the tracker's existing microsecond identity/storage contract explicit. Reject finer nonzero precision instead of truncating it into colliding zone IDs. Exact trailing-zero fractions remain supported.

59 new regression/control methods; 2,369 retained tests, 2,428 total passing.
Three prior test files change expected build identity only; no retained methods/assertions/fixtures are weakened.
No new strategy, execution capability, database-schema migration or automatic history repair.
Tracker schema remains 3. Valid microsecond identity hashes remain unchanged.
Back up state and extract fresh. Existing sub-microsecond tracker records require verified recovery review; they are not silently rekeyed or deleted. Native Windows/MT5 and real broker-data replay remain outstanding gates.
