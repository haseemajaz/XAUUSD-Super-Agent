# Deep Software Audit — v2.5.7

## Outcome

This pass targeted operational evidence and recovery boundaries: audit-log
tamper detection, unavailable news data, runtime health state, live paper
checks, and ledger schema compatibility. Nine related issues were corrected.

## Fixed findings

### Audit lineage

1. **Per-record hashes could not detect deletion or reordering**
   - Each line authenticated itself but had no dependency on prior lines.
   - New records contain `previous_event_hash`, and verification checks the
     chain.

2. **Logger instances could fork the in-process chain**
   - Each logger used its own lock and cached no shared path state.
   - Resolved paths share an in-process lock and refresh the prior hash before
     append.

3. **Corrupt existing logs were appended to**
   - Initialization did not validate prior content.
   - Existing JSON, hashes, and chain continuity are verified before use.

### News and health state

4. **Missing calendar looked clear**
   - A missing CSV became an empty event list and returned “No blocking event.”
   - Source availability is explicit, with optional fail-closed behavior.

5. **Invalid health metrics appeared healthy**
   - NaN or negative cycle/threshold values made comparisons false.
   - Thresholds and observations now have strict numeric validation.

### Paper checker

6. **Malformed expiry configuration was accepted**
   - Non-finite or nonpositive hours caused inconsistent time exits.
   - Expiry is validated during checker construction.

7. **Invalid stored geometry propagated**
   - NaN levels or excursions could bypass comparisons and reach persistence.
   - Stored geometry and excursions are validated before outcome math.

8. **Future open time bypassed expiry**
   - Negative age remained open.
   - It now closes once as an explicit data error.

### Ledger recovery

9. **Schema compatibility was implicit**
   - The paper ledger had ad-hoc migrations without `user_version`.
   - Supported version is recorded; newer databases are rejected before
     mutation.

## Verification

- 204/204 unit and regression tests passed.
- Python compilation passed.
- New tests cover audit edits and concurrent instances, missing-news policy,
  health validation, checker configuration/geometry/future time, and future
  ledger schemas.
- No order-placement code was introduced.

## Remaining risks before enhancements

### Operational

1. The shared audit lock coordinates threads and logger instances in one
   process, not multiple OS processes. Add platform-specific file locking if
   several processes may write the same log.
2. Choose and document the production news policy. The code exposes fail-open
   and fail-closed behavior; the default remains permissive for compatibility.
3. Run process-kill and WAL recovery tests against a copied production-sized
   ledger.

### Engineering debt

4. Add strict numeric validation to every direct ledger write.
5. Add a migration registry and backup-before-migration policy for future
   ledger schema versions.
6. Make health snapshots accept an injected clock for deterministic
   long-duration and future-time tests.
7. Consolidate SQLite handling between the scanner database and paper ledger.

### Research governance

8. Calendar availability and policy must be recorded with every qualified
   decision.
9. Do not compare paper outcomes across builds without preserving rule version,
   data snapshot, and broker assumptions.
10. Continue shadow validation before adding strategy variants.

## Recommendation

Use v2.5.7 as the next baseline. Before enhancing strategy logic, decide the
production news fail-closed policy and complete crash/recovery plus
multi-process audit tests.